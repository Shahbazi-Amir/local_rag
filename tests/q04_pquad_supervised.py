"""Research-only supervised witness ranking + independent out-of-fold verifier.

Fixed PQuAD Validation groups disjoint from both previous experiments. The
learned scores are not entailment, an answer, or a product/G2 decision.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from math import exp, isfinite, log
from pathlib import Path
import json
import re
from time import perf_counter

from q04_pquad_witness import (
    SOURCE, STOP, WORD, Witness, digest, evaluate, normalized, read_source, sentence_ranges,
)

RANGES = {"excluded_prior": (0, 48), "train": (48, 72), "calibration": (72, 88),
          "holdout": (88, 104), "reserved": (104, 120)}
ROLES = ("train", "calibration", "holdout")
PARAGRAPHS, QUESTIONS, FOLDS = 5, 12, 4
EPOCHS, RATE, L2 = 100, .8, .005
GRID = tuple(i / 20 for i in range(21)) + (.975, .99, .995, None)
GRID = tuple(sorted(x for x in GRID if x is not None)) + (None,)
ARMS = ("rank_score", "oof_verifier")
SUFFIXES = ("ترین", "هایی", "های", "اند", "شان", "مان", "تان", "تر", "ها")
NUMERIC = re.compile(r"[0-9]")
YEAR = re.compile(r"(?<![0-9])[0-9]{3,4}(?![0-9])")
NEGATION = frozenset(("نه", "نیست", "نبود", "نشد", "نکرد", "ندارد", "نداشت", "هرگز", "بدون"))
# Generic Persian interrogatives only, fixed before examining held labels.
NUMBER_Q = re.compile(r"\b(?:چند|چقدر|چندمین|چه تعداد|چه مقدار|چه میزان)\b")
TIME_Q = re.compile(r"\b(?:کی|چه زمانی|چه سالی|چه سال|چه تاریخی|چه مدت|چه دوره)\b")
PERSON_Q = re.compile(r"\b(?:چه کسی|چه کسانی|که بود|که بودند|توسط چه)\b")
PLACE_Q = re.compile(r"\b(?:کجا|کدام شهر|کدام کشور|در کدام|چه مکانی)\b")
EXPLAIN_Q = re.compile(r"\b(?:چرا|چگونه|چطور|به چه دلیل)\b")

RANK_FEATURES = (
    "exact_coverage", "stem_coverage", "idf_coverage", "exact_bigram_coverage",
    "lexical_precision", "stem_precision", "query_context_coverage",
    "query_span_coverage", "word_length", "sentence_fraction", "sentence_position",
    "number_query", "time_query", "person_query", "place_query", "explain_query",
    "numeric_present", "year_present", "numeric_query_match", "time_query_year",
    "negation_query", "negation_sentence", "negation_mismatch", "number_anchor_coverage",
    "rare_term_coverage", "nonquery_content", "question_length",
)
VERIFY_FEATURES = RANK_FEATURES + (
    "top_rank_score", "runner_up_score", "top_gap", "mean_rank_score",
    "candidate_count", "one_candidate", "relative_top_gap",
)


@dataclass(frozen=True)
class Linear:
    weights: tuple
    bias: float

    def score(self, features):
        if len(features) != len(self.weights):
            raise ValueError("feature_dimension_mismatch")
        return sigmoid(self.bias + sum(x * w for x, w in zip(features, self.weights)))


def sigmoid(z):
    if z >= 0:
        return 1 / (1 + exp(-z))
    x = exp(z)
    return x / (1 + x)


def fingerprint(model):
    # Reproducible digest, not a released weight artifact.
    return digest(json.dumps([model.bias.hex(), [w.hex() for w in model.weights]],
                             separators=(",", ":")).encode())


def fit(rows, nfeatures):
    """Fixed class-balanced L2 logistic regression with no external model."""
    classes = Counter(y for _, y in rows)
    if set(classes) != {0, 1} or not nfeatures:
        raise ValueError("training_requires_both_classes")
    if any(len(x) != nfeatures or any(not isfinite(v) or not 0 <= v <= 1 for v in x)
           for x, _ in rows):
        raise ValueError("invalid_features")
    # Each class contributes half the objective. Equal weights within class,
    # no fitting against calibration or holdout, all hyperparams fixed.
    weighted = [(x, y, .5 / classes[y]) for x, y in rows]
    w = [0.] * nfeatures
    b = 0.
    for _ in range(EPOCHS):
        g = [L2 * a for a in w]
        gb = 0.
        for x, y, weight in weighted:
            err = weight * (sigmoid(b + sum(a * v for a, v in zip(w, x))) - y)
            gb += err
            for i, v in enumerate(x):
                g[i] += err * v
        w = [a - RATE * v for a, v in zip(w, g)]
        b -= RATE * gb
    return Linear(tuple(w), b)


def words(s):
    return WORD.findall(normalized(s))


def content(tokens):
    return [t for t in tokens if t not in STOP and t != "شود"]


def stem(t):
    # Deliberately light, bounded, feature-only Persian affix removal.
    if len(t) <= 4 or any(c.isdigit() for c in t):
        return t
    for ending in SUFFIXES:
        if t.endswith(ending) and len(t) - len(ending) >= 3:
            return t[:-len(ending)]
    return t


def ratio(a, b):
    return a / b if b else 0.


def features(context, question):
    """Only source sentence boundaries and question/context; never use labels."""
    spans = sentence_ranges(context)
    if not spans:
        return []
    qnorm = normalized(question)
    qw = words(question)
    qc = content(qw)
    qset, qstem = set(qc), {stem(t) for t in qc}
    qbig = set(zip(qc, qc[1:]))
    qnums = {t for t in qw if NUMERIC.search(t)}
    no, tm, pe, pl, ex = (float(bool(pattern.search(qnorm)))
                          for pattern in (NUMBER_Q, TIME_Q, PERSON_Q, PLACE_Q, EXPLAIN_Q))
    qneg = bool(set(qw) & NEGATION)
    sentence_words = [words(context[a:b]) for a, b in spans]
    sentence_content = [content(w) for w in sentence_words]
    sets = [set(w) for w in sentence_content]
    allwords = set().union(*sets)
    weights = {t: 1 + log((1 + len(sets)) / (1 + sum(t in w for w in sets)))
               for t in sorted(qset)}
    denom = sum(weights.values())
    rare = {t for t in qset if sum(t in w for w in sets) == 1}
    out = []
    for pos, ((lo, hi), raw, sc, sset) in enumerate(zip(spans, sentence_words, sentence_content, sets)):
        sstem = {stem(t) for t in sc}
        sbig = set(zip(sc, sc[1:]))
        snorm = normalized(context[lo:hi])
        n = float(bool(NUMERIC.search(snorm)))
        yr = float(bool(YEAR.search(snorm)))
        sneg = bool(set(raw) & NEGATION)
        if qset and sset:
            # Smallest interval covering all matched query tokens inside
            # this sentence, as a coherence feature not a citation.
            positions = [i for i, t in enumerate(sc) if t in qset]
            proximity = ratio(len(positions), positions[-1] - positions[0] + 1) if positions else 0.
        else:
            proximity = 0.
        row = (
            ratio(len(qset & sset), len(qset)),
            ratio(len(qstem & sstem), len(qstem)),
            ratio(sum(weights[t] for t in sorted(qset & sset)), denom),
            ratio(len(qbig & sbig), len(qbig)),
            ratio(len(qset & sset), len(sset)),
            ratio(len(qstem & sstem), len(sstem)),
            ratio(len(qset & allwords), len(qset)),
            proximity,
            min(len(sc) / 80, 1.),
            ratio(hi - lo, len(context)),
            ratio(pos, len(spans) - 1),
            no, tm, pe, pl, ex, n, yr, no * n, tm * yr,
            float(qneg), float(sneg), float(qneg != sneg),
            ratio(len(qnums & set(raw)), len(qnums)),
            ratio(len(rare & sset), len(rare)),
            ratio(len(sset - qset), len(sset)),
            min(len(qc) / 20, 1.),
        )
        out.append((lo, hi, row))
    return out


def prepare(articles, *, ranges=RANGES):
    """Decide membership by titles/context hashes/qids before reading labels."""
    ordered = sorted(articles, key=lambda a: digest(a["title"].encode()))
    if (len(ordered) < ranges["reserved"][1]
            or len({a["title"] for a in ordered}) != len(ordered)):
        raise ValueError("invalid_group_count")
    splits = {role: ordered[lo:hi] for role, (lo, hi) in ranges.items()}
    # Reserve groups' titles only; never inspect their questions or contexts.
    excluded = splits["excluded_prior"]
    seen_text = {digest(p["context"].encode()) for a in excluded for p in a["paragraphs"]}
    seen_ids = {str(q["id"]) for a in excluded for p in a["paragraphs"] for q in p["qas"]}
    plan, skipped = {}, {}
    for role in ROLES:
        selected, duplicates, capped = [], 0, 0
        for a in splits[role]:
            group = digest(a["title"].encode())
            for j, p in enumerate(a["paragraphs"][:PARAGRAPHS]):
                ctx = p["context"]
                key = digest(ctx.encode())
                if key in seen_text:
                    duplicates += 1
                    continue
                seen_text.add(key)
                ordered_q = sorted(p["qas"], key=lambda q: digest(str(q["id"]).encode()))
                capped += max(0, len(ordered_q) - QUESTIONS)
                for q in ordered_q[:QUESTIONS]:
                    qid = str(q["id"])
                    if qid in seen_ids:
                        raise ValueError("cross_group_query_id_overlap")
                    seen_ids.add(qid)
                    selected.append((group, j, ctx, q))
        plan[role] = selected
        skipped[role] = {"duplicate_contexts_excluded": duplicates, "question_cap_excluded": capped}
    groups = {role: [digest(a["title"].encode()) for a in items] for role, items in splits.items()}
    return plan, groups, skipped


def parse(plan):
    cases = []
    for group, paragraph, context, q in plan:
        if type(q["is_impossible"]) is not bool:
            raise ValueError("invalid_answerability")
        impossible = q["is_impossible"]
        spans = set()
        if not impossible:
            for a in q["answers"]:
                lo, text = a["answer_start"], a["text"]
                if (type(lo) is int and isinstance(text, str) and text and
                        0 <= lo < lo + len(text) <= len(context) and context[lo:lo + len(text)] == text):
                    spans.add((lo, lo + len(text)))
        cases.append({"id": str(q["id"]), "group": group, "paragraph": paragraph, "context": context,
                      "question": q["question"], "impossible": impossible, "spans": tuple(sorted(spans))})
    return cases


def scorable(case):
    return case["impossible"] or bool(case["spans"])


def correct(case, lo, hi):
    return int(not case["impossible"] and any(lo <= a < b <= hi for a, b in case["spans"]))


def prepare_cases(data):
    return [(c, features(c["context"], c["question"])) for c in data]


def fit_rank(prepared):
    rows = [(x, correct(c, lo, hi)) for c, fs in prepared if scorable(c)
            for lo, hi, x in fs]
    return fit(rows, len(RANK_FEATURES)), dict(Counter(y for _, y in rows))


def proposal(rank, fs):
    if not fs:
        return None
    scores = [rank.score(x) for _, _, x in fs]
    order = sorted(range(len(scores)), key=lambda i: (-scores[i], fs[i][1] - fs[i][0], fs[i][0]))
    top = order[0]
    lo, hi, x = fs[top]
    value = scores[top]
    runner = scores[order[1]] if len(order) > 1 else 0.
    gap = max(0., value - runner)
    vf = x + (value, runner, gap, ratio(sum(scores), len(scores)), min(len(fs) / 15, 1.),
              float(len(fs) == 1), ratio(gap, value))
    return Witness(lo, hi, value), vf


def oof_rank_verifier(train, group_order):
    """Ranker predictions used for verifier fitting are group-out-of-fold."""
    fold_for = {g: i % FOLDS for i, g in enumerate(group_order)}
    if any(c["group"] not in fold_for for c, _ in train):
        raise ValueError("unknown_train_group")
    if len(group_order) < FOLDS or len(set(group_order)) != len(group_order):
        raise ValueError("invalid_train_groups")
    folds = []
    rows = []
    seen = set()
    for i in range(FOLDS):
        fitting = [(c, f) for c, f in train if fold_for[c["group"]] != i]
        validation = [(c, f) for c, f in train if fold_for[c["group"]] == i]
        rk, counts = fit_rank(fitting)
        stats = Counter()
        for c, f in validation:
            if c["id"] in seen:
                raise ValueError("duplicate_oof_prediction")
            seen.add(c["id"])
            stats["cases"] += 1
            if not scorable(c):
                stats["unmapped"] += 1
                continue
            p = proposal(rk, f)
            if p is None:
                stats["without_candidate"] += 1
                continue
            w, x = p
            y = correct(c, w.start, w.end)
            rows.append((x, y))
            stats["correct" if y else "incorrect"] += 1
        folds.append({"fold": i, "train_groups": sorted({c["group"] for c, _ in fitting}),
                      "validation_groups": sorted({c["group"] for c, _ in validation}),
                      "rank_rows": counts, "rank_sha256": fingerprint(rk), **stats})
    if len(seen) != len(train):
        raise ValueError("missing_oof_prediction")
    verifier = fit(rows, len(VERIFY_FEATURES))
    rank, rank_counts = fit_rank(train)
    return rank, verifier, folds, rank_counts, dict(Counter(y for _, y in rows))


def score_cases(prepared, rank, verifier):
    first, second = [], []
    for c, fs in prepared:
        p = proposal(rank, fs)
        if p:
            witness, vf = p
            verified = Witness(witness.start, witness.end, verifier.score(vf))
        else:
            witness, verified = None, None
        first.append((c, witness))
        second.append((c, verified))
    return {"rank_score": first, "oof_verifier": second}


def calibrate(rows):
    scans = [(cutoff, evaluate(rows, cutoff)) for cutoff in GRID]
    cutoff, metrics = min(scans, key=lambda pair: (pair[1]["unsupported"], -pair[1]["witness_match"],
                                                   float("inf") if pair[0] is None else pair[0]))
    return {"cutoff": cutoff, "metrics": metrics,
            "grid": [{"cutoff": c, "unsupported": m["unsupported"], "witness_match": m["witness_match"],
                      "correct_abstention": m["correct_abstention"], "false_abstention": m["false_abstention"]}
                     for c, m in scans]}


def summarize(data):
    return {"cases": len(data), "positive": sum(not c["impossible"] for c in data),
            "negative": sum(c["impossible"] for c in data),
            "unmapped": sum(not scorable(c) for c in data)}


def run(articles, *, ranges=RANGES):
    start = perf_counter()
    plan, groups, skipped = prepare(articles, ranges=ranges)
    train = parse(plan["train"])
    calibration = parse(plan["calibration"])
    if any(not x["positive"] or not x["negative"] for x in (summarize(train), summarize(calibration))):
        raise ValueError("train_calibration_require_both_classes")
    rank, verifier, folds, rank_counts, verify_counts = oof_rank_verifier(prepare_cases(train), groups["train"])
    cal_rows = score_cases(prepare_cases(calibration), rank, verifier)
    frozen = {"rank_sha256": fingerprint(rank), "verifier_sha256": fingerprint(verifier),
              "arms": {arm: calibrate(cal_rows[arm]) for arm in ARMS},
              "training_config": {"epochs": EPOCHS, "rate": RATE, "l2": L2, "folds": FOLDS,
                                  "rank_features": RANK_FEATURES, "verifier_features": VERIFY_FEATURES}}
    freeze_sha = digest(json.dumps(frozen, sort_keys=True, separators=(",", ":")).encode())
    # Only now access holdout question gold. No adaptive threshold, training,
    # fold selection or tuning based on these outcomes.
    held = parse(plan["holdout"])
    if not summarize(held)["positive"] or not summarize(held)["negative"]:
        raise ValueError("holdout_requires_both_classes")
    scored = score_cases(prepare_cases(held), rank, verifier)
    measured = {arm: evaluate(scored[arm], frozen["arms"][arm]["cutoff"], details=True) for arm in ARMS}
    return {"schema": "q04-pquad-supervised-witness.v1", "source": SOURCE,
            "scope": "passage-local candidate selection and selective abstention; not generated answer or corpus-wide answerability",
            "selection": {"title_sha256_sorted_half_open": ranges, "groups": groups,
                          "excluded_contexts_and_caps": skipped, "first_paragraphs": PARAGRAPHS,
                          "first_qid_sha256_per_paragraph": QUESTIONS,
                          "prior_062_and_witness_groups_excluded": len(groups["excluded_prior"]),
                          "reserved_questions_accessed": False, "official_train_test_accessed": False},
            "train": {**summarize(train), "rank_labels": rank_counts, "verifier_labels": verify_counts,
                      "folds": folds},
            "calibration": summarize(calibration), "frozen": frozen, "frozen_sha256": freeze_sha,
            "holdout": measured,
            # Predeclared diagnostic of ranking quality without abstention,
            # never another chosen threshold or product fallback.
            "ungated_rank_diagnostic": evaluate(scored["rank_score"], 0),
            "elapsed_seconds": perf_counter() - start, "external_model_loaded": False,
            "learned_weight_artifacts_published": False, "api_dispatches": 0}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    receipt = run(read_source(args.dataset))
    args.receipt.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"frozen_sha256": receipt["frozen_sha256"], "train": {k:v for k,v in receipt["train"].items() if k != "folds"},
                      "calibration": receipt["calibration"],
                      "calibration_arms": {k: {"cutoff": a["cutoff"], **a["metrics"]} for k, a in receipt["frozen"]["arms"].items()},
                      "holdout": {k: {a: b for a, b in v.items() if a != "cases"} for k, v in receipt["holdout"].items()},
                      "ungated_rank_diagnostic": receipt["ungated_rank_diagnostic"], "elapsed_seconds": receipt["elapsed_seconds"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
