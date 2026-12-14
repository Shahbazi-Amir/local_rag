from pathlib import Path
import tempfile
import unittest

from knowledge_manifest import build_txt_manifest, compare_membership, verify_manifest


class MembershipTest(unittest.TestCase):
    def test_revision_delta_matches_full_rebuild_with_corpus_isolation(self):
        with tempfile.TemporaryDirectory() as root:
            a = Path(root) / "a.txt"
            b = Path(root) / "b.txt"
            a.write_text("كتاب اول\n")
            b.write_text("سند دوم\n")
            before = build_txt_manifest("a", [a, b])
            self.assertEqual(before, build_txt_manifest("a", [b, a]))
            other = build_txt_manifest("b", [a, b])
            self.assertTrue(verify_manifest(before).isdisjoint(verify_manifest(other)))
            with self.assertRaises(ValueError):
                compare_membership(before, other)

            a.write_text("كتاب تازه\n")
            after = build_txt_manifest("a", [a, b])
            delta = compare_membership(before, after)
            self.assertEqual([len(delta[key]) for key in ("added", "removed", "unchanged")],
                             [1, 1, 1])
            updated_ids = verify_manifest(before) - set(delta["removed"]) | set(delta["added"])
            self.assertEqual(updated_ids, verify_manifest(after))

    def test_corrupted_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "a.txt"
            source.write_text("متن")
            manifest = build_txt_manifest("corpus", [source])
            manifest["members"][0]["end"] += 1
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verify_manifest(manifest)
