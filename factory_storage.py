"""Bounded local workspace admission policy, not an operating-system disk quota.

Measure logical file sizes in Factory plus the registry SQLite files. Existing
data is never truncated to enforce a lower limit. Preserve a free-space reserve
on each involved filesystem. External models, external backups and legacy
artifact stores are outside this policy.
"""
from pathlib import Path
from shutil import disk_usage
import stat

MIB=1024**2
PRIVATE_LIMIT=256*MIB
MAX_PRIVATE_LIMIT=4096*MIB
DISK_RESERVE=128*MIB
METADATA_RESERVE=1*MIB


def quota_bytes(value):
    if type(value) is not int or not 256<=value<=4096:
        raise ValueError("invalid_private_quota")
    return value*MIB


def validate_limit(value):
    if type(value) is not int or not PRIVATE_LIMIT<=value<=MAX_PRIVATE_LIMIT or value%MIB:
        raise ValueError("invalid_private_quota")
    return value


def file_size(path):
    try:
        info=path.lstat()
    except FileNotFoundError:
        return 0
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("invalid_private_storage_entry")
    return info.st_size


def logical_usage(root,db):
    root,db=Path(root),Path(db)
    if root.is_symlink() or db.is_symlink():
        raise ValueError("invalid_private_storage_entry")
    total=0
    for path in root.rglob("*"):
        try:
            info=path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("invalid_private_storage_entry")
        total+=info.st_size
    for suffix in ("","-journal","-wal","-shm"):
        path=db.with_name(db.name+suffix)
        if not path.resolve().is_relative_to(root.resolve()):
            total+=file_size(path)
        elif path.is_symlink():
            raise ValueError("invalid_private_storage_entry")
    return total


def available_disk(root,db):
    # Both filesystems must have the reserve. Conservative when different.
    return min(disk_usage(root).free,disk_usage(Path(db).parent).free)


def storage_status(root,db,limit):
    used=logical_usage(root,db)
    free=available_disk(root,db)
    return {"policy":"factory-admission.v1","limit_bytes":limit,"used_bytes":used,
            "disk_free_bytes":free,"disk_reserve_bytes":DISK_RESERVE,
            "admissible_bytes":max(0,min(limit-used,free-DISK_RESERVE)),
            "over_quota":used>limit,"disk_low":free<DISK_RESERVE}


def require_space(root,db,limit,extra=0):
    if type(extra) is not int or extra<0:
        raise ValueError("invalid_private_reservation")
    state=storage_status(root,db,limit)
    if state["used_bytes"]+extra>limit:
        raise ValueError("private_quota")
    if state["disk_free_bytes"]<DISK_RESERVE+extra:
        raise ValueError("private_disk_headroom")
    return state


def child_file_limit(max_bytes):
    """Apply a per-file bound in the child, never a preexec_fn in a thread."""
    import resource
    if type(max_bytes) is not int or max_bytes<1:
        raise ValueError("private_quota")
    _,hard=resource.getrlimit(resource.RLIMIT_FSIZE)
    bound=max_bytes if hard==resource.RLIM_INFINITY else min(max_bytes,hard)
    resource.setrlimit(resource.RLIMIT_FSIZE,(bound,hard))
