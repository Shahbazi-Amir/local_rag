from hashlib import sha256
from pathlib import Path
import stat
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from conversion_archive import ArchiveLimits, stage_zip


class ArchiveIntakeTest(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.temp)
        self.archive = self.root / "source.zip"
        self.dest = self.root / "out"

    def make(self, rows, compression=0):
        with ZipFile(self.archive, "w", compression=compression) as z:
            for name, data in rows:
                z.writestr(name, data)

    def test_lineage_and_unsupported_members(self):
        self.make([("a/paper.md", b"$$x^2$$"), ("b/paper.md", b"other"),
                   ("nested.zip", b"not opened")])
        manifest = stage_zip(self.archive, self.dest)
        self.assertEqual(manifest["archive_sha256"], sha256(self.archive.read_bytes()).hexdigest())
        first, second, third = manifest["members"]
        self.assertNotEqual(first["stored_path"], second["stored_path"])
        self.assertEqual((self.dest / first["stored_path"]).read_bytes(), b"$$x^2$$")
        self.assertEqual(first["sha256"], sha256(b"$$x^2$$").hexdigest())
        self.assertEqual(third["state"], "rejected")
        self.assertTrue((self.dest / "manifest.json").is_file())

    def test_unsafe_paths(self):
        for name in ("../escape.txt", "/absolute.txt", "a/../b.txt", "C:/bad.txt",
                     "a\\bad.txt", "a//bad.txt"):
            with self.subTest(name=name):
                self.make([(name, b"bad")])
                with self.assertRaises(ValueError):
                    stage_zip(self.archive, self.dest)
                self.assertFalse(self.dest.exists())

    def test_duplicate_and_prefix_collision(self):
        for rows in ([("A.txt", b"a"), ("a.TXT", b"b")],
                     [("a.txt", b"a"), ("a.txt/b.md", b"b")],
                     [("a.txt/b.md", b"b"), ("a.txt", b"a")]):
            self.make(rows)
            with self.assertRaises(ValueError):
                stage_zip(self.archive, self.dest)
            self.assertFalse(self.dest.exists())

    def test_symlink(self):
        entry = ZipInfo("link.md")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.make([(entry, b"elsewhere")])
        with self.assertRaises(ValueError):
            stage_zip(self.archive, self.dest)
        self.assertFalse(self.dest.exists())

    def test_bounds_and_ratio(self):
        self.make([("a.txt", b"x" * 4096)], ZIP_DEFLATED)
        for limits in (ArchiveLimits(member_bytes=100), ArchiveLimits(total_bytes=100),
                       ArchiveLimits(ratio=2), ArchiveLimits(archive_bytes=16)):
            with self.assertRaises(ValueError):
                stage_zip(self.archive, self.dest, limits=limits)
            self.assertFalse(self.dest.exists())

    def test_cancel_removes_incomplete_stage(self):
        self.make([("a.txt", b"some content")])
        def cancel():
            if self.dest.exists():
                raise RuntimeError("cancelled")
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            stage_zip(self.archive, self.dest, check_cancel=cancel)
        self.assertFalse(self.dest.exists())

    def test_preserve_existing_destination(self):
        self.make([("a.txt", b"x")])
        self.dest.mkdir()
        (self.dest / "keep").write_text("unchanged")
        with self.assertRaises(FileExistsError):
            stage_zip(self.archive, self.dest)
        self.assertEqual((self.dest / "keep").read_text(), "unchanged")


if __name__ == "__main__":
    unittest.main()
