from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import sys
import json

from factory_validation import _verify_gguf_file, load_pinned_gguf


class GGUFPinsTests(TestCase):
    def test_exact_stream_and_pre_native_rejection(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            data=b"GGUF"+b"fixture only"
            path=root/"weight.gguf"
            path.write_bytes(data)
            pin={"bytes":len(data),"sha256":sha256(data).hexdigest()}
            symlink=root/"hf-cache-link"
            symlink.symlink_to(path)
            check=Mock()
            self.assertEqual(_verify_gguf_file(symlink,pin,check),path.resolve())
            check.assert_called()
            for raw,reason in ((b"GGUF","gguf_size_mismatch"),
                               (b"BAD!"+data[4:],"gguf_format_mismatch"),
                               (b"GGUF"+b"x"*(len(data)-4),"gguf_sha_mismatch")):
                path.write_bytes(raw)
                with self.assertRaisesRegex(ValueError,reason):
                    _verify_gguf_file(path,pin)
            loader=Mock()
            with patch.dict(sys.modules,{"llama_cpp":SimpleNamespace(Llama=loader)}):
                with self.assertRaisesRegex(ValueError,"gguf_size_mismatch"):
                    load_pinned_gguf(path,n_ctx=256)
                loader.assert_not_called()
                path.write_bytes(data)
                with patch("factory_validation.verify_local_gguf",return_value=path.resolve()):
                    load_pinned_gguf(path,n_ctx=256)
                loader.assert_called_once_with(model_path=str(path.resolve()),n_ctx=256)

    def test_manifest_known_identity(self):
        manifest=json.loads((Path(__file__).resolve().parents[1]/"packaging/model-manifest.json").read_bytes())
        q=manifest["models"]["qwen"]
        self.assertEqual(q["revision"],"d084dedd60884cec9c960aa48c95701366b0d71a")
        self.assertEqual(q["sha256"],"f521a15453fd7f820e8467f4a307c99e44f5ab9cc24273d2fe67cd7cb1288f05")
        self.assertEqual(q["bytes"],986045824)
