"""Bounded ZIP intake for Document Factory. No conversion, OCR or indexing.

Input must be a privately staged, immutable upload. A completed manifest is the
only publication marker. Archive member names are metadata, never disk paths.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import shutil
import stat
import time
import unicodedata
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED

SUPPORTED = frozenset({".txt", ".md", ".markdown", ".html", ".htm", ".csv", ".pdf", ".docx"})
BLOCK = 65536


@dataclass(frozen=True)
class ArchiveLimits:
    archive_bytes: int = 16 * 1024**2
    total_bytes: int = 32 * 1024**2
    member_bytes: int = 16 * 1024**2
    entries: int = 200
    ratio: int = 200
    seconds: int = 30

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 for n in vars(self).values()):
            raise ValueError("archive limits must be positive integers")


def _safe_name(info):
    raw = info.orig_filename
    if (not raw or len(raw.encode("utf-8")) > 1024 or
            any(ord(c) < 32 or ord(c) == 127 or c in "\\:" for c in raw)):
        raise ValueError("unsafe archive member name")
    path = raw[:-1] if info.is_dir() else raw
    parts = path.split("/")
    if any(p in ("", ".", "..") or p.endswith((" ", ".")) for p in parts):
        raise ValueError("unsafe archive member path")
    name = "/".join(unicodedata.normalize("NFC", p) for p in parts)
    mode = stat.S_IFMT(info.external_attr >> 16)
    if mode not in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
        raise ValueError("nonregular archive member")
    return name


def _validate(infos, limits, check):
    if len(infos) > limits.entries:
        raise ValueError("too many archive entries")
    explicit, files, directories = set(), set(), set()
    total, rows = 0, []
    for info in infos:
        check()
        name = _safe_name(info)
        key = name.casefold()
        ancestors = {"/".join(key.split("/")[:i]) for i in range(1, len(key.split("/")))}
        if key in explicit or ancestors & files:
            raise ValueError("duplicate or conflicting archive path")
        explicit.add(key)
        directories.update(ancestors)
        if info.is_dir():
            if key in files or info.file_size != 0:
                raise ValueError("invalid archive directory")
            directories.add(key)
            continue
        if key in directories:
            raise ValueError("conflicting archive path")
        files.add(key)
        if info.flag_bits & 1 or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
            raise ValueError("encrypted or unsupported compression")
        if (info.file_size < 0 or info.compress_size < 0 or
                info.file_size > limits.member_bytes or
                info.file_size > limits.ratio * max(1, info.compress_size)):
            raise ValueError("archive member exceeds limits")
        total += info.file_size
        if total > limits.total_bytes:
            raise ValueError("archive expanded size exceeds limit")
        rows.append((info, name))
    return rows


def stage_zip(archive: Path, destination: Path, *, limits=ArchiveLimits(), check_cancel=None):
    """Stage supported members and a lineage manifest in a NEW directory.

    Fail the entire container on malformed/unsafe entries. Unsupported members,
    including nested archives, are reported but not extracted. On failure remove
    only the new destination created here. Caller must keep original ZIP private.
    """
    archive, destination = Path(archive), Path(destination)
    deadline = time.monotonic() + limits.seconds

    def check():
        if check_cancel is not None:
            check_cancel()
        if time.monotonic() > deadline:
            raise TimeoutError("archive intake time limit")

    with archive.open("rb") as source:
        digest, raw_bytes = sha256(), 0
        while True:
            check()
            block = source.read(BLOCK)
            if not block:
                break
            raw_bytes += len(block)
            if raw_bytes > limits.archive_bytes:
                raise ValueError("archive compressed size exceeds limit")
            digest.update(block)
        source.seek(0)
        with ZipFile(source) as bundle:
            rows = _validate(bundle.infolist(), limits, check)
            destination.mkdir(mode=0o700, exist_ok=False)
            try:
                members = destination / "members"
                members.mkdir(mode=0o700)
                records, expanded = [], 0
                for info, name in rows:
                    check()
                    suffix = Path(name).suffix.casefold()
                    record = {"original_member": info.orig_filename,
                              "relative_name": name, "bytes": info.file_size}
                    if suffix not in SUPPORTED:
                        record.update(state="rejected", reason="unsupported_format")
                    else:
                        filename = sha256(name.encode("utf-8")).hexdigest() + suffix
                        target = members / filename
                        h, size = sha256(), 0
                        with bundle.open(info) as inp, target.open("xb") as out:
                            while True:
                                check()
                                block = inp.read(BLOCK)
                                if not block:
                                    break
                                size += len(block)
                                expanded += len(block)
                                if (size > info.file_size or size > limits.member_bytes or
                                        expanded > limits.total_bytes):
                                    raise ValueError("archive expanded size exceeds limit")
                                h.update(block)
                                out.write(block)
                        if size != info.file_size:
                            raise ValueError("archive member size mismatch")
                        record.update(state="staged", sha256=h.hexdigest(),
                                      stored_path="members/" + filename)
                    records.append(record)
                check()
                manifest = {"schema": "document-archive.v1", "archive_sha256": digest.hexdigest(),
                            "archive_bytes": raw_bytes, "members": records}
                temporary = destination / "manifest.tmp"
                temporary.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                                                indent=2) + "\n", encoding="utf-8")
                temporary.replace(destination / "manifest.json")
                return manifest
            except BaseException:
                shutil.rmtree(destination)
                raise
