"""Read-only, stdlib-only preflight of the Intel Mac installation inputs.

No install, download, model execution, private corpus, or acceptance claim.
Run from an independently SHA-verified, extracted source bundle.
"""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from factory_validation import verify_encoder_pins, verify_local_gguf


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def name_key(name):
    return re.sub(r"[-_.]+","-",name).lower()


def parse_lock(text):
    result={}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        row=re.fullmatch(r"([A-Za-z0-9._-]+)==([A-Za-z0-9.+!-]+) --hash=sha256:([a-f0-9]{64})",line.strip())
        if not row:
            raise ValueError("invalid_lock_row")
        name,version,pin=row.groups()
        key=name_key(name)
        if key in result:
            raise ValueError("duplicate_locked_package")
        result[key]=(version,pin)
    if not result:
        raise ValueError("empty_lock")
    return result


def verify_wheelhouse(folder, lock):
    """Match exact wheel bytes, not just package version or basename."""
    pins=parse_lock(lock)
    candidates={key:[] for key in pins}
    for path in folder.glob("*.whl"):
        if not path.is_file():
            continue
        parts=path.name[:-4].split("-")
        if len(parts) not in (5,6):
            continue
        key=name_key(parts[0])
        if key in pins and parts[1]==pins[key][0]:
            candidates[key].append(path)
    rows=[]
    for key,(version,pin) in sorted(pins.items()):
        # Require exactly one version-matching wheel to prevent ambiguous pip selection.
        possible=candidates[key]
        if len(possible)!=1:
            raise ValueError(f"wheel_missing_or_ambiguous:{key}")
        wheel=possible[0]
        if digest(wheel)!=pin:
            raise ValueError(f"wheel_sha_mismatch:{key}")
        rows.append({"package":key,"version":version,"filename":wheel.name,
                     "bytes":wheel.stat().st_size,"sha256":pin})
    return rows


def verify_bundle(root, expected_manifest_sha):
    manifest=root/"SOURCE_SHA256.json"
    if digest(manifest)!=expected_manifest_sha:
        raise ValueError("source_manifest_pin_mismatch")
    files=json.loads(manifest.read_text())
    if not isinstance(files,dict) or not files:
        raise ValueError("invalid_source_manifest")
    for name,pin in files.items():
        relative=Path(name)
        path=root/relative
        if relative.is_absolute() or ".." in relative.parts or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("invalid_source_path")
        if not path.is_file() or digest(path)!=pin:
            raise ValueError(f"source_sha_mismatch:{name}")
    return len(files)


def platform_receipt():
    if platform.system()!="Darwin" or platform.machine()!="x86_64":
        raise ValueError("target_requires_intel_mac")
    version=platform.mac_ver()[0]
    if version.split(".")[0]!="12":
        raise ValueError("target_requires_macos_12")
    if sys.version_info[:2]!=(3,11):
        raise ValueError("target_requires_cpython_311")
    if platform.python_implementation()!="CPython":
        raise ValueError("target_requires_cpython_311")
    return {"os":version,"machine":platform.machine(),"python":platform.python_version(),
            "ram_bytes":int(subprocess.check_output(["/usr/sbin/sysctl","-n","hw.memsize"],text=True)),
            "cpu_logical":int(subprocess.check_output(["/usr/sbin/sysctl","-n","hw.logicalcpu"],text=True))}


def run(args):
    receipt=platform_receipt()
    receipt["source_files"]=verify_bundle(ROOT,args.source_manifest_sha)
    lock=(ROOT/"packaging/full-macos-intel-py311.txt").read_text()
    receipt["wheels"]=verify_wheelhouse(args.wheelhouse,lock)
    models=json.loads((ROOT/"packaging/model-manifest.json").read_text())["models"]
    e5=models["e5"]
    verify_encoder_pins(args.e5,e5["revision"],(ROOT/e5["files_sha256"]).read_text())
    verify_local_gguf(args.gguf)
    language=args.ocr_runtime/"node_modules/@tesseract.js-data/fas"/models["ocr_fas"]["filename"]
    if not language.is_file() or digest(language)!=models["ocr_fas"]["sha256"]:
        raise ValueError("ocr_language_missing_or_sha_mismatch")
    if not shutil.which("node") or not shutil.which("npm"):
        raise ValueError("node_or_npm_missing")
    receipt.update({"schema":"mac-input-preflight.v1","e5_revision":e5["revision"],
                    "gguf_sha256":models["qwen"]["sha256"],"ocr_language_sha256":models["ocr_fas"]["sha256"],
                    "disk_free_bytes":shutil.disk_usage(ROOT).free,
                    "wheel_bytes":sum(row["bytes"] for row in receipt["wheels"]),
                    "installation":"NOT_RUN","runtime":"NOT_RUN","air_gap":"NOT_TESTED",
                    "thermal":"NOT_MEASURED","acceptance":False})
    # Write only an explicit new receipt outside the source and input directories.
    with args.receipt.open("x",encoding="utf-8") as out:
        json.dump(receipt,out,ensure_ascii=False,indent=2)
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("wheelhouse","e5","gguf","ocr-runtime","receipt"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--source-manifest-sha",required=True)
    args=parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{64}",args.source_manifest_sha):
        parser.error("invalid manifest pin")
    output=args.receipt.resolve()
    for folder in (ROOT,args.wheelhouse,args.e5,args.ocr_runtime,args.gguf.parent):
        if output.is_relative_to(folder.resolve()):
            parser.error("receipt must be outside source and input directories")
    print(json.dumps(run(args),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
