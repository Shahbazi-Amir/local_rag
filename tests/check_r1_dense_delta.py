"""Compare incremental and full E5 builds on synthetic TXT corpora."""

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_runtime import configure_torch, run_experiment
from knowledge_dense import build_dense_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    revision = args.e5.name

    with TemporaryDirectory() as directory:
        root = Path(directory)
        keep, edit, remove, add = [root / f"{name}.txt"
                                   for name in ("keep", "edit", "remove", "add")]
        for path, phrase in zip((keep, edit, remove, add), (
            "کتابخانه روز شنبه باز است.", "مهلت ثبت نام ده روز است.",
            "بایگانی قدیمی بسته شد.", "نشریه هر ماه منتشر می‌شود.",
        ), strict=True):
            path.write_text(phrase, encoding="utf-8")
        old = build_dense_index(model, revision, "dev-a", [keep, edit, remove])
        edit.write_text("مهلت ثبت نام بیست روز است.", encoding="utf-8")
        start = perf_counter()
        delta = build_dense_index(model, revision, "dev-a", [add, edit, keep], old)
        delta_time = perf_counter() - start
        start = perf_counter()
        full = build_dense_index(model, revision, "dev-a", [keep, edit, add])
        full_time = perf_counter() - start
        assert delta.manifest == full.manifest
        np.testing.assert_allclose(delta.vectors, full.vectors, atol=1e-6, rtol=0)
        questions = ["مهلت ثبت نام چقدر است؟", "کتابخانه چه روزی باز است؟"]
        got = list(delta.search(model, revision, questions, 3))
        expected = list(full.search(model, revision, questions, 3))
        for left, right in zip(got, expected, strict=True):
            assert [chunk.id for chunk, _ in left] == [chunk.id for chunk, _ in right]
            np.testing.assert_allclose([score for _, score in left],
                                       [score for _, score in right], atol=2e-6, rtol=0)
        other = build_dense_index(model, revision, "dev-b", [keep])
        assert other.chunks[0].id not in {chunk.id for chunk in delta.chunks}
        empty = build_dense_index(model, revision, "dev-a", [], delta)
        assert list(empty.search(model, revision, questions, 3)) == [[], []]
        print(f"revision={revision} max_abs_error={np.max(abs(delta.vectors-full.vectors)):.9g} "
              f"delta_seconds={delta_time:.3f} full_seconds={full_time:.3f} "
              "matched_rankings=2/2 corpora=2 delete_all=ok")


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
