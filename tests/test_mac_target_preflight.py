"""Model-free Mac input preflight contracts; no claim of Mac execution."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("mac_target_preflight",Path(__file__).resolve().parents[1]/"packaging/mac_target_preflight.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MacPreflightTests(TestCase):
    def test_hash_and_ambiguity(self):
        with TemporaryDirectory() as work:
            folder=Path(work)
            data=b"fixture bytes, not an actual wheel"
            pin=sha256(data).hexdigest()
            lock=f"test-pkg==1.0 --hash=sha256:{pin}"
            file=folder/"test_pkg-1.0-py3-none-any.whl"
            with self.assertRaisesRegex(ValueError,"wheel_missing_or_ambiguous"):
                module.verify_wheelhouse(folder,lock)
            file.write_bytes(data)
            self.assertEqual(module.verify_wheelhouse(folder,lock)[0]["sha256"],pin)
            file.write_bytes(b"tamper")
            with self.assertRaisesRegex(ValueError,"wheel_sha_mismatch"):
                module.verify_wheelhouse(folder,lock)
            file.write_bytes(data)
            (folder/"test_pkg-1.0-1-py3-none-any.whl").write_bytes(data)
            with self.assertRaisesRegex(ValueError,"wheel_missing_or_ambiguous"):
                module.verify_wheelhouse(folder,lock)
            with self.assertRaisesRegex(ValueError,"duplicate_locked_package"):
                module.parse_lock(lock+"\n"+lock.replace("test-pkg","test_pkg"))

    def test_external_manifest_pin_and_source_tamper(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            data=b"fixture"
            (root/"app.py").write_bytes(data)
            raw=json.dumps({"app.py":sha256(data).hexdigest()}).encode()
            (root/"SOURCE_SHA256.json").write_bytes(raw)
            pin=sha256(raw).hexdigest()
            self.assertEqual(module.verify_bundle(root,pin),1)
            with self.assertRaisesRegex(ValueError,"source_manifest_pin_mismatch"):
                module.verify_bundle(root,"0"*64)
            (root/"app.py").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"source_sha_mismatch"):
                module.verify_bundle(root,pin)

    def test_wrong_platform_rejected(self):
        with patch.object(module.platform,"system",return_value="Linux"):
            with self.assertRaisesRegex(ValueError,"target_requires_intel_mac"):
                module.platform_receipt()
        with patch.object(module.platform,"system",return_value="Darwin"),patch.object(module.platform,"machine",return_value="arm64"):
            with self.assertRaisesRegex(ValueError,"target_requires_intel_mac"):
                module.platform_receipt()
