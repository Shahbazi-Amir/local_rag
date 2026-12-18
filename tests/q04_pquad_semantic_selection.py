"""Freeze final unused validation groups without reading their labels early."""
from q04_pquad_supervised import PARAGRAPHS, QUESTIONS, prepare, parse

RANGES = {"excluded_prior": (0, 104), "train": (104, 104), "calibration": (104, 112),
          "holdout": (112, 120), "reserved": (120, 120)}


def prepare_reserved(articles, ranges=None):
    ranges = RANGES if ranges is None else ranges
    p, groups, skipped = prepare(articles, ranges=ranges)
    if p["train"] or groups["train"]:
        raise ValueError("model_training_scope_forbidden")
    return p, {"title_sha256_sorted_half_open": ranges, "groups": groups,
               "duplicate_contexts_and_caps": skipped, "first_paragraphs": PARAGRAPHS,
               "first_qid_sha256_per_paragraph": QUESTIONS,
               "prior_groups_excluded": len(groups["excluded_prior"]),
               "training_cases": 0, "official_train_test_accessed": False}


def load_cases(plan):
    return parse(plan)
