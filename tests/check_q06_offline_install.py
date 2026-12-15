"""Fresh, model-free Linux install and loopback journey under kernel net isolation.

Wheel hashes are captured at acquisition, not independent upstream approval.
No models, private sources or external-generation calls are required.
"""
import argparse
import errno
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import resource
import socket
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def prepare(work):
    requirements = ROOT / "packaging/factory-linux-py311.txt"
    expected = dict(row.strip().lower().replace("_","-").split("==")
                    for row in requirements.read_text().splitlines() if row.strip())
    wheels = {}
    for path in sorted((work / "wheels").glob("*.whl")):
        name, version, *_ = path.name.split("-")
        name = name.lower().replace("_", "-")
        assert name not in wheels and expected.get(name) == version, path.name
        wheels[name] = {"filename":path.name,"version":version,"sha256":digest(path),
                        "bytes":path.stat().st_size}
    assert set(wheels) == set(expected), (set(wheels),set(expected))
    (work / "acquired-wheel-lock.txt").write_text("".join(
        f"{name}=={row['version']} --hash=sha256:{row['sha256']}\n"
        for name,row in sorted(wheels.items())))
    (work / "wheels.json").write_text(json.dumps(wheels,indent=2))
    print("Acquired exact wheel set:",len(wheels),flush=True)


def prove_isolation(host_namespace):
    assert sys.platform == "linux"
    assert os.getuid() != 0, "test must run unprivileged"
    namespace = os.readlink("/proc/self/ns/net")
    assert namespace != host_namespace, "same network namespace as acquisition"
    devices = sorted(line.split(":",1)[0].strip()
                     for line in Path("/proc/net/dev").read_text().splitlines()[2:])
    assert devices == ["lo"], devices
    routes = Path("/proc/net/route").read_text().splitlines()[1:]
    assert not routes or all(row.split()[0] == "lo" for row in routes), routes
    with socket.socket() as test:
        test.bind(("127.0.0.1",0))
    with socket.socket() as test:
        test.settimeout(2)
        try:
            test.connect(("192.0.2.1",9))
        except OSError as exc:
            assert exc.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EACCES,errno.EPERM), repr(exc)
            blocked = errno.errorcode[exc.errno]
        else:
            raise AssertionError("non-loopback connection succeeded")
    return {"namespace":namespace,"acquisition_namespace":host_namespace,
            "network_devices":devices,"nonloopback_probe":blocked,"loopback_bind":True}


def run(work, host_namespace):
    start=perf_counter()
    isolation=prove_isolation(host_namespace)
    env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
             LOCAL_RAG_ARVAN_POLICY="/not-present",LOCAL_RAG_ARVAN_POLICY_SHA="invalid",
             ARVAN_GATEWAY_API_KEY="", NO_PROXY="127.0.0.1,localhost",
             OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="2",MKL_NUM_THREADS="2")
    for key in ("http_proxy","https_proxy","all_proxy","HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","PYTHONPATH"):
        env.pop(key,None)
    venv=work/"venv"
    subprocess.run([sys.executable,"-m","venv",str(venv)],check=True,env=env,timeout=60)
    py=str(venv/"bin/python")
    subprocess.run([py,"-m","pip","--disable-pip-version-check","install","--no-index",
                    "--no-deps","--require-hashes","--find-links",str(work/"wheels"),
                    "-r",str(work/"acquired-wheel-lock.txt")],check=True,env=env,timeout=120)
    subprocess.run([py,"-m","pip","check"],check=True,env=env,timeout=30)
    freeze=subprocess.check_output([py,"-m","pip","freeze"],text=True,env=env)
    subprocess.run([py,"-B","-m","unittest","discover","-s","tests",
                    "-p","test_factory_package.py","-v"],cwd=ROOT,env=env,check=True,timeout=90)
    bundle=work/"local-rag-factory.zip"
    subprocess.run([py,"-B",str(ROOT/"packaging/build_core.py"),"--output",str(bundle)],
                   check=True,env=env,timeout=30)
    report={"scope":"fresh Linux Python 3.11 model-free Factory install, not Intel macOS",
            "exit":0,"isolation":isolation,"python":subprocess.check_output([py,"-VV"],text=True).strip(),
            "platform":platform.platform(),"fresh_venv":True,"offline_install":True,
            "pip_check":True,"frozen":freeze.splitlines(),"wheels":json.loads((work/"wheels.json").read_text()),
            "wheel_pin_provenance":"acquisition receipt, not independently reviewed lock",
            "isolated_source_bundle_cli":True,"bundle_sha256":digest(bundle),
            "bundle_bytes":bundle.stat().st_size,"elapsed_seconds":perf_counter()-start,
            "peak_child_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "actual_models_loaded":False,"new_api_dispatches":0}
    (work/"offline-install.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("prepare","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--host-namespace")
    args=p.parse_args()
    if args.action=="prepare":
        prepare(args.work)
    else:
        if not args.host_namespace:
            p.error("--host-namespace required")
        run(args.work,args.host_namespace)
