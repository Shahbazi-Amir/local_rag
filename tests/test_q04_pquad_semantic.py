import copy
from hashlib import sha1
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from qa_span import SpanProposal
from q04_pquad_semantic import (
    ALLOWED, LICENSE, MAX_MODEL_BYTES, MODEL_SHA, REPO, REQUIRED, REVISION, WEIGHT,
    Inference, calibrate, choose_window, evaluate, evaluate_reserved, grade,
    validate_metadata, validate_preflight, verified_file,
)
from q04_pquad_semantic_selection import prepare_reserved


RANGES = {"excluded_prior": (0, 2), "train": (2, 2), "calibration": (2, 4),
          "holdout": (4, 6), "reserved": (6, 6)}


def metadata():
    files = [{"rfilename": name, "size": 20, "blobId": "a" * 40} for name in sorted(REQUIRED - {WEIGHT})]
    files.append({"rfilename": WEIGHT, "size": 700_000_000,
                  "lfs": {"size": 700_000_000, "sha256": MODEL_SHA}})
    files.append({"rfilename": "pytorch_model.bin", "size": 700_000_000})
    return {"id": REPO, "sha": REVISION, "cardData": {"license": LICENSE},
            "pipeline_tag": "question-answering", "siblings": files}


def fixture():
    articles = []
    for i in range(6):
        ctx = f"در آزمایش {i} مقدار جریان منفی ۲٫۵ آمپر ثبت شد."
        value = "منفی ۲٫۵ آمپر"
        articles.append({"title": f"عنوان {i}", "paragraphs": [{"context": ctx, "qas": [
            {"id": f"{i}-a", "question": "مقدار جریان چند آمپر بود؟", "is_impossible": False,
             "answers": [{"text": value, "answer_start": ctx.index(value)}]},
            {"id": f"{i}-b", "question": "رنگ دستگاه چیست؟", "is_impossible": True, "answers": []}]}]})
    return articles


def mock_infer(context, question):
    if "مقدار جریان" in question:
        value = "منفی ۲٫۵ آمپر"
        lo = context.index(value)
        p = SpanProposal(lo, lo + len(value), value, 5.)
    else:
        p = SpanProposal(0, 2, context[:2], -2.)
    return Inference(p, 1, 21, "scored", .01)


class SemanticProbeTests(unittest.TestCase):
    def test_metadata_ignores_pickle_requires_exact_pin(self):
        pin = validate_metadata(metadata())
        self.assertEqual(set(pin["files"]), REQUIRED)
        self.assertNotIn("pytorch_model.bin", pin["files"])
        self.assertEqual(validate_preflight(pin)[WEIGHT]["sha256"], MODEL_SHA)
        bad = metadata()
        next(a for a in bad["siblings"] if a["rfilename"] == WEIGHT)["lfs"]["sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "weight_pin_mismatch"):
            validate_metadata(bad)

    def test_reject_license_revision_size_duplicate(self):
        for key, value, reason in [
            ("sha", "b"*40, "revision_mismatch"), ("cardData", {"license": "unknown"}, "license_mismatch"),
            ("pipeline_tag", "text-generation", "pipeline_mismatch")]:
            bad = metadata()
            bad[key] = value
            with self.assertRaisesRegex(ValueError, reason):
                validate_metadata(bad)
        bad = metadata()
        weight = next(a for a in bad["siblings"] if a["rfilename"] == WEIGHT)
        weight["size"] = MAX_MODEL_BYTES
        weight["lfs"]["size"] = MAX_MODEL_BYTES
        with self.assertRaisesRegex(ValueError, "size_limit"):
            validate_metadata(bad)
        bad = metadata()
        bad["siblings"].append(bad["siblings"][0])
        with self.assertRaisesRegex(ValueError, "duplicate_files"):
            validate_metadata(bad)

    def test_small_git_blob_exact_bytes(self):
        with TemporaryDirectory() as work:
            path = Path(work) / "vocab.txt"
            raw = b"abc"
            path.write_bytes(raw)
            blob = sha1(b"blob 3\0" + raw).hexdigest()
            self.assertEqual(len(verified_file(path, {"bytes": 3, "git_blob": blob})), 64)
            path.write_bytes(b"abd")
            with self.assertRaisesRegex(ValueError, "git_blob_mismatch"):
                verified_file(path, {"bytes": 3, "git_blob": blob})

    def test_window_margin_selection_and_tie(self):
        p = SpanProposal(2, 5, "abc", 3.)
        q = SpanProposal(9, 10, "x", 3.)
        self.assertEqual(choose_window([None, p, q]), q)
        self.assertIsNone(choose_window([None]))
        self.assertEqual(choose_window([q, SpanProposal(0, 1, "z", 4.)]).text, "z")

    def test_exact_offset_not_merely_text_and_signed_value(self):
        text = "منفی ۲٫۵ و منفی ۲٫۵"
        v = "منفی ۲٫۵"
        one = SpanProposal(0, len(v), v, 4.)
        two = SpanProposal(text.rindex(v), len(text), v, 4.)
        case = {"context": text, "spans": ((0, len(v)),), "impossible": False,
                "id": "p", "group": "g", "paragraph": 0}
        self.assertEqual(grade(case, Inference(one, 1, 9, "scored", .1), 0), ("exact_span", True))
        self.assertEqual(grade(case, Inference(two, 1, 9, "scored", .1), 0), ("wrong_span", True))
        bad = SpanProposal(0, len(v), "مثبت ۲٫۵", 4.)
        with self.assertRaisesRegex(ValueError, "source_range"):
            grade(case, Inference(bad, 1, 9, "scored", .1), 0)

    def test_no_answer_cutoff_and_diagnostics(self):
        plan, _ = prepare_reserved(fixture(), ranges=RANGES)
        from q04_pquad_semantic_selection import load_cases
        rows = [(c, mock_infer(c["context"], c["question"])) for c in load_cases(plan["calibration"])]
        frozen = calibrate(rows)
        self.assertEqual(frozen["metrics"]["unsupported"], 0)
        self.assertEqual(frozen["metrics"]["exact_span"], 2)
        self.assertEqual(evaluate(rows, 0, ungated=True)["false_answer"], 2)
        self.assertEqual(evaluate(rows, None)["false_abstention"], 2)

    def test_holdout_mutation_cannot_change_freeze(self):
        data = fixture()
        observed = []
        first = evaluate_reserved(data, mock_infer, "pin", ranges=RANGES, freeze_callback=observed.append)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]["frozen_sha256"], first["frozen_sha256"])
        plan, groups = prepare_reserved(data, ranges=RANGES)
        held = set(groups["groups"]["holdout"])
        from q04_pquad_witness import digest
        changed = copy.deepcopy(data)
        for a in changed:
            if digest(a["title"].encode()) in held:
                a["paragraphs"][0]["qas"][0]["answers"] = []
        # Preserve one positive mapped holdout case so both classes still exist.
        for a in changed:
            if digest(a["title"].encode()) in held:
                ctx = a["paragraphs"][0]["context"]
                value = "منفی ۲٫۵ آمپر"
                a["paragraphs"][0]["qas"][0]["answers"] = [{"text":value,"answer_start":ctx.index(value)}]
                break
        second = evaluate_reserved(changed, mock_infer, "pin", ranges=RANGES)
        self.assertEqual(first["frozen_sha256"], second["frozen_sha256"])
        self.assertEqual(second["holdout"]["reference_unmapped"], 1)
        self.assertNotIn("question", second["holdout"]["cases"][0])

    def test_skip_not_counted_as_exact_and_unmapped_not_a_negative(self):
        case = {"context": "عدد ۲", "spans": ((4, 5),), "impossible": False,
                "id": "a", "group": "g", "paragraph": 0}
        result = Inference(None, 9, 0, "window_limit", .1)
        self.assertEqual(grade(case, result, 0), ("false_abstention", False))
        self.assertEqual(grade({**case, "spans": ()}, result, 0), ("reference_unmapped", False))


if __name__ == "__main__":
    unittest.main()
