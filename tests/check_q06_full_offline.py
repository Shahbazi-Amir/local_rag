"""Acquire a fixed Linux CPU wheel set; install fresh and run packaged real models offline."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile
from email.parser import BytesParser

from check_q06_offline_install import prove_isolation

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def prepare(work):
    rows = (ROOT / "packaging/full-linux-py311.txt").read_text().splitlines()
    expected = dict(row.lower().replace("_", "-").split("==") for row in rows if row.strip())
    expected.update({"torch": "2.5.1+cpu", "llama-cpp-python": "0.3.29"})
    wheels = {}
    for path in sorted((work / "wheels").glob("*.whl")):
        name, version, *_ = path.name.split("-")
        name = name.lower().replace("_", "-")
        assert name not in wheels and expected.get(name) == version, path.name
        with ZipFile(path) as archive:
            metadata, = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
            meta = BytesParser().parsebytes(archive.read(metadata))
            license_files = [n for n in archive.namelist() if ".dist-info/" in n and
                             "license" in n.lower()]
        wheels[name] = {"filename": path.name, "version": version, "sha256": digest(path),
                        "bytes": path.stat().st_size,
                        "license_expression": meta.get("License-Expression"),
                        "license_classifiers": [c for c in meta.get_all("Classifier", []) if c.startswith("License ::")],
                        "license_files": license_files}
    assert set(wheels) == set(expected), (set(expected)-set(wheels), set(wheels)-set(expected))
    # Reuse the already observed five model-free Linux hashes.
    for row in (ROOT / "packaging/factory-linux-py311.sha256.txt").read_text().splitlines():
        spec, pin = row.split(" --hash=sha256:")
        name, version = spec.split("==")
        assert wheels[name]["version"] == version and wheels[name]["sha256"] == pin, name
    (work / "full-wheel-lock.txt").write_text("".join(
        f"{name}=={row['version']} --hash=sha256:{row['sha256']}\n"
        for name, row in sorted(wheels.items())))
    assert (work / "full-wheel-lock.txt").read_bytes() == (ROOT / "packaging/full-linux-py311.sha256.txt").read_bytes(), "full_lock_drift"
    (work / "full-wheels.json").write_text(json.dumps(wheels, indent=2))
    print("Fixed Linux CPU wheel set:", len(wheels), "bytes:", sum(x["bytes"] for x in wheels.values()), flush=True)


def run(work, host_namespace):
    started = perf_counter()
    isolation = prove_isolation(host_namespace)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               ARVAN_GATEWAY_API_KEY="", NO_PROXY="127.0.0.1,localhost",
               OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="2", MKL_NUM_THREADS="2",
               PYTHONDONTWRITEBYTECODE="1")
    for key in list(env):
        if key.lower() in ("http_proxy", "https_proxy", "all_proxy", "pythonpath", "hf_token") or key.startswith("LOCAL_RAG_ARVAN_"):
            env.pop(key, None)
    venv = work / "fresh"
    assert not venv.exists()
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, env=env, timeout=60)
    py = str(venv / "bin/python")
    subprocess.run([py, "-m", "pip", "--disable-pip-version-check", "install", "--no-index",
                    "--no-deps", "--require-hashes", "--find-links", str(work/"wheels"),
                    "-r", str(work/"full-wheel-lock.txt")], check=True, env=env, timeout=240)
    subprocess.run([py, "-m", "pip", "check"], check=True, env=env, timeout=30)
    freeze = subprocess.check_output([py, "-m", "pip", "freeze"], env=env, text=True)
    bundle = work / "full-source.zip"
    subprocess.run([py, "-B", str(ROOT/"packaging/build_core.py"), "--output", str(bundle)],
                   check=True, env=env, timeout=30)
    source = work / "source"
    assert not source.exists()
    with ZipFile(bundle) as archive:
        archive.extractall(source)
    model = json.loads((source/"packaging/model-manifest.json").read_text())["models"]
    result = subprocess.run([py, "-B", str(source/"packaging/smoke_factory_local.py"),
                             "--e5", str(work/"model"/model["e5"]["revision"]),
                             "--gguf", str(work/"qwen"/model["qwen"]["filename"]),
                             "--receipt", str(work/"real-model-smoke.json"), "--repeats", "1",
                             "--article-dir", str(work/"articles")],
                            check=True, env=env, cwd=source, timeout=300)
    report = {"scope": "fresh Linux x86_64 CPU E5/GGUF packaged Factory HTTP smoke; not Mac or scientific acceptance",
              "exit": result.returncode, "isolation": isolation, "platform": platform.platform(),
              "python": subprocess.check_output([py, "-VV"], env=env, text=True).strip(),
              "pip_check": True, "frozen": freeze.splitlines(),
              "wheel_pin_provenance": "all 35 hashes pinned from successful run 49530895195",
              "bundle_sha256": digest(bundle), "bundle_bytes": bundle.stat().st_size,
              "real_model_smoke": json.loads((work/"real-model-smoke.json").read_text()),
              "elapsed_seconds": perf_counter()-started,
              "peak_child_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
              "new_api_dispatches": 0}
    (work/"full-offline.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("prepare", "run"))
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--host-namespace")
    a = p.parse_args()
    if a.action == "prepare":
        prepare(a.work)
    else:
        if not a.host_namespace:
            p.error("--host-namespace required")
        run(a.work, a.host_namespace)
