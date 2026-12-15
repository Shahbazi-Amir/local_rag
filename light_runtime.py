"""Local RAG resource limits and a supervisor for expensive commands."""

import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
from uuid import uuid4

THREADS = 2
BATCH_SIZE = 4
SWAP_LIMIT = 1024 ** 3
INTERVAL = 0.5
RUNTIME = Path(__file__).resolve().parent / ".m00-runtime" / "light"
_GROUP = "LOCAL_RAG_LIGHT_GROUP"
_SESSION = "LOCAL_RAG_LIGHT_SESSION"
_state = threading.local()


class ResourceStop(RuntimeError):
    pass


def configure_threads():
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = str(THREADS)
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ["RAYON_NUM_THREADS"] = str(THREADS)
    os.environ["UV_THREADPOOL_SIZE"] = str(THREADS)


def configure_torch():
    configure_threads()
    import torch

    torch.set_num_threads(THREADS)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    return torch


def managed():
    return os.environ.get(_GROUP) == str(os.getpgrp())


def host_resources():
    if sys.platform == "darwin":
        swap = subprocess.check_output(["/usr/sbin/sysctl", "-n", "vm.swapusage"],
                                       text=True, timeout=2, stderr=subprocess.DEVNULL)
        match = re.search(r"used\s*=\s*([\d.]+)([KMGTP])", swap)
        if match is None:
            raise ValueError("unrecognized macOS swap measurement")
        used = int(float(match[1]) * 1024 ** ("KMGTP".index(match[2]) + 1))
        vm = subprocess.check_output(["/usr/bin/vm_stat"], text=True, timeout=2)
        page_size = int(re.search(r"page size of (\d+) bytes", vm)[1])
        pages = sum(int(re.search(rf"^{key}:\s+(\d+)", vm, re.M)[1]) for key in
                    ("Pages active", "Pages wired down", "Pages occupied by compressor"))
        return used, pages * page_size
    if sys.platform.startswith("linux"):
        mem = {p.split(":")[0]: int(p.split()[1]) * 1024
               for p in Path("/proc/meminfo").read_text().splitlines()}
        return mem["SwapTotal"] - mem["SwapFree"], mem["MemTotal"] - mem["MemAvailable"]
    raise ValueError("unsupported resource measurement platform")


def check_macos_pressure():
    report = {}
    if sys.platform != "darwin":
        return report
    try:
        memory = subprocess.check_output(["/usr/bin/memory_pressure", "-Q"], text=True, timeout=3)
        reported = re.search(r"free percentage:\s*(\d+)%", memory)
        report["memory_free_percent"] = int(reported[1]) if reported else None
    except (OSError, subprocess.SubprocessError):
        report["memory_free_percent"] = None
    try:
        thermal = subprocess.check_output(["/usr/bin/pmset", "-g", "therm"], text=True, timeout=3)
        limits = re.findall(r"CPU_(?:Speed|Scheduler)_Limit\s*[:=]\s*(\d+)", thermal)
        warnings = re.findall(r"(?:Thermal|Performance) Warning Level\s*[:=]\s*(\d+)", thermal)
        if "failed to get" in thermal.lower() or "no cpu power status" in thermal.lower():
            report["thermal_pressure_high"] = None
        else:
            report["thermal_pressure_high"] = (any(int(limit) < 100 for limit in limits)
                                               or any(int(level) > 0 for level in warnings))
    except (OSError, subprocess.SubprocessError):
        report["thermal_pressure_high"] = None
    return report


class LightSession:
    def __init__(self):
        self.identifier = os.environ.get(_SESSION) or uuid4().hex
        self._pressure = {}
        self._pressure_at = float("-inf")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", self.identifier):
            raise ValueError("invalid light session identifier")

    def sample(self, phase, group=None):
        try:
            swap, ram = host_resources()
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
            raise ResourceStop("cannot measure host swap and RAM") from exc
        RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
        state_path = RUNTIME / f"session-{self.identifier}.json"
        with state_path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if state_path.exists():
                state = json.loads(state_path.read_text())
                if state["stopped"]:
                    raise ResourceStop("light session stopped; swap limit was exceeded")
            else:
                state = {"baseline": swap, "stopped": False}
            delta = swap - state["baseline"]
            state["stopped"] = delta > SWAP_LIMIT
            if state["stopped"] or not state_path.exists():
                temporary = state_path.with_suffix(".tmp")
                temporary.write_text(json.dumps(state))
                temporary.replace(state_path)
        record = {"time": time.time(), "session": self.identifier, "phase": phase,
                  "swap_bytes": swap, "swap_baseline_bytes": state["baseline"],
                  "swap_growth_bytes": delta, "host_ram_bytes": ram,
                  "host_load_1m": os.getloadavg()[0]}
        try:
            rows = subprocess.check_output(["/bin/ps", "-axo", "pid=,pgid=,%cpu=,rss="],
                                           text=True, timeout=2)
            processes = [row.split() for row in rows.splitlines()]
            selected = [row for row in processes if len(row) == 4 and
                        (int(row[1]) == group if group is not None else int(row[0]) == os.getpid())]
            record.update(cpu_percent=sum(float(row[2]) for row in selected),
                          rss_bytes=sum(int(row[3]) for row in selected) * 1024)
        except (OSError, ValueError, subprocess.SubprocessError):
            record.update(cpu_percent=None, rss_bytes=None)
        pressure_stop = False
        if os.environ.get("LOCAL_RAG_PILOT_PRESSURE") == "1":
            now = time.monotonic()
            if phase in ("start", "finish", "waiting") or now - self._pressure_at >= 5:
                self._pressure = check_macos_pressure()
                self._pressure_at = now
            record.update(self._pressure)
            free = self._pressure.get("memory_free_percent")
            pressure_stop = self._pressure.get("thermal_pressure_high") or (free is not None and free < 10)
        record["swap_limit_exceeded"] = state["stopped"]
        with (RUNTIME / "resources.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(record) + "\n")
        if state["stopped"]:
            raise ResourceStop("swap grew by more than 1 GiB since session start")
        if pressure_stop:
            raise ResourceStop("high host memory or thermal pressure")

    @contextmanager
    def work(self, *, wait=True):
        if managed() or getattr(_state, "session", None) is self:
            yield
            return
        self.sample("waiting")
        with (RUNTIME / "heavy.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            except BlockingIOError as exc:
                raise ResourceStop("another heavy task already holds the project lock") from exc
            self.sample("start")
            previous = getattr(_state, "session", None)
            _state.session = self
            try:
                yield
                self.sample("finish")
            finally:
                _state.session = previous


SESSION = LightSession()


def in_process_work():
    return getattr(_state, "session", None) is not None


def checkpoint(group=None):
    session = getattr(_state, "session", None)
    if session:
        session.sample("running", group)


def close_group(process):
    """Clean up only the process group created for this command."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        process.wait()
        return
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        pass
    # The group leader may already have exited while test children still run.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


@contextmanager
def handle_termination():
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def interrupted(signum, frame):
        raise SystemExit(128 + signum)

    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def run_managed(command):
    configure_threads()
    if managed():
        return subprocess.call(command)
    try:
        with handle_termination(), SESSION.work():
            env = dict(os.environ, **{_SESSION: SESSION.identifier})
            process = subprocess.Popen([sys.executable, "-B", __file__, "--exec-group", *command],
                                       start_new_session=True, env=env)
            try:
                while True:
                    try:
                        result = process.wait(timeout=INTERVAL)
                    except subprocess.TimeoutExpired:
                        SESSION.sample("running", process.pid)
                    else:
                        SESSION.sample("exit", process.pid)
                        return result if result >= 0 else 128 - result
            finally:
                close_group(process)
    except ResourceStop as exc:
        print(f"Local RAG: {exc}", file=sys.stderr)
        return 75


def run_ocr(command, image, timeout):
    configure_threads()
    with SESSION.work():
        own_group = not managed()
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, start_new_session=own_group) as process:
            try:
                deadline = time.monotonic() + timeout
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    try:
                        stdout, stderr = process.communicate(image, timeout=min(remaining, INTERVAL))
                    except subprocess.TimeoutExpired:
                        image = None
                        if own_group:
                            SESSION.sample("ocr", process.pid)
                    else:
                        if process.returncode:
                            raise subprocess.CalledProcessError(process.returncode, command, stdout, stderr)
                        return stdout
            finally:
                if own_group:
                    close_group(process)
                elif process.poll() is None:
                    process.kill()


def run_experiment(entry):
    if managed() or {"-h", "--help"}.intersection(sys.argv[1:]):
        return entry()
    return run_managed([sys.executable, "-B", *sys.argv])


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--exec-group" and os.getpgrp() == os.getpid():
        os.environ[_GROUP] = str(os.getpgrp())
        os.execvp(sys.argv[2], sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("a command is required")

    return run_managed(command)


if __name__ == "__main__":
    raise SystemExit(main())
