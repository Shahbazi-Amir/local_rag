import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import light_runtime as light


class LightRuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.runtime = Path(temp)
        self.enterContext(patch.object(light, "RUNTIME", self.runtime))
        self.enterContext(patch.dict(light.os.environ, {light._SESSION: "regression"}))
        self.session = light.LightSession()

    def test_limit_is_strict_and_persists_across_process_sessions(self):
        limit = light.SWAP_LIMIT
        with patch.object(light, "host_resources", side_effect=[(20, 200), (20 + limit, 200),
                                                               (21 + limit, 200), (20, 200)]):
            self.session.sample("start")
            light.LightSession().sample("boundary")
            with self.assertRaisesRegex(light.ResourceStop, "more than 1 GiB"):
                self.session.sample("above")
            with self.assertRaisesRegex(light.ResourceStop, "session stopped"):
                light.LightSession().sample("after pressure")
        rows = [json.loads(row) for row in (self.runtime / "resources.jsonl").read_text().splitlines()]
        self.assertEqual([row["swap_limit_exceeded"] for row in rows], [False, False, True])

    def test_heavy_work_holds_the_project_lock_and_releases_on_exit(self):
        with patch.object(light, "host_resources", return_value=(20, 200)):
            with self.session.work(), (self.runtime / "heavy.lock").open("a") as contender:
                with self.assertRaises(BlockingIOError):
                    light.fcntl.flock(contender, light.fcntl.LOCK_EX | light.fcntl.LOCK_NB)
            with (self.runtime / "heavy.lock").open("a") as contender:
                light.fcntl.flock(contender, light.fcntl.LOCK_EX | light.fcntl.LOCK_NB)

    def test_missing_swap_blocks_work(self):
        with patch.object(light, "host_resources", side_effect=PermissionError):
            with self.assertRaisesRegex(light.ResourceStop, "cannot measure"):
                with self.session.work():
                    self.fail("heavy work started without telemetry")

    def test_supervisor_ends_child_group_after_swap_trip(self):
        pid_file = self.runtime / "pgid"
        code = ("import os, pathlib, sys, time; "
                "pathlib.Path(sys.argv[1]).write_text(str(os.getpgrp())); time.sleep(20)")

        def resources():
            growth = light.SWAP_LIMIT + 1 if pid_file.exists() else 0
            return growth, 200

        with patch.object(light, "SESSION", self.session), patch.object(light, "host_resources", resources):
            self.assertEqual(light.run_managed([sys.executable, "-c", code, str(pid_file)]), 75)
        with self.assertRaises(ProcessLookupError):
            light.os.killpg(int(pid_file.read_text()), 0)


if __name__ == "__main__":
    unittest.main()
