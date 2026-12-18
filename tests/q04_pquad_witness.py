"""Research-only, passage-local witness / abstention diagnostic on pinned PQuAD.

No answer generation, models, network, product defaults or official Test access.
The score is lexical evidence availability, not probability or entailment.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha1, sha256
import json
from math import log
from pathlib import Path
import re
from time import perf_counter
from unicodedata import decimal

SOURCE = {
    "repository": "AUT-NLP/PQuAD",
    "revision": "b1724102bdb2f00a61c8ca9f81250ceff9db1872",
    "path": "Dataset/Validation.json",
    "blob": "e1f5675030a792de861b1d04ec290655ed03ca2c",
    "sha256": "56bda77e921c233236ce960c12ac6d99aa6a4a6d7706573e885842d37ab67396",
    "bytes": 3487669,
    "license": "CC-BY-SA-4.0",
    "citation": "10.1016/j.csl.2023.101486",
}
SCOPES = {"excluded_prior": (0, 16), "dev": (16, 32), "holdout": (32, 48)}
PARAGRAPHS, QUESTIONS = 3, 6
ARMS = ("literal", "distinctive_contrast")
GRID = (0, .1, .2, .3, .4, .5, .6, .7, .8, .9, .95, 1, None)
MAX_SENTENCE_CHARS = 1400
SEP = re.compile(r"(?<=[.!?؟])\s+|[\r\n]+")
WORD = re.compile(r"[^\W_]+", re.UNICODE)
STOP = frozenset("از به در با برای که و را یا تا این آن یک چه چند چگونه چرا کدام کی آیا چیست بود بودند شد شدند است هستند شده می‌شود می‌باشد میشود میباشد کند کرد می باشد هست راجع مورد درباره بر نیز همان".split())


@dataclass(frozen=True)
class Witness:
    start: int
    end: int
    score: float


def digest(raw):
    return sha256(raw).hexdigest()


def read_source(path):
    raw = path.read_bytes()
    if (len(raw) != SOURCE["bytes"] or digest(raw) != SOURCE["sha256"]
            or sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != SOURCE["blob"]):
        raise ValueError("pquad_validation_pin_mismatch")
    return json.loads(raw)["data"]


def normalized(text):
    return "".join(str(decimal(c)) if c.isdecimal() else c for c in text
                   if c not in "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670\u0640") \
        .replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ").casefold()


def tokens(text):
    return set(WORD.findall(normalized(text))) - STOP


def sentence_ranges(text):
    """Return exact, non-overlapping source ranges; never manufacture a quote."""
    result = []
    pos = 0
    for m in [*SEP.finditer(text), None]:
        end = m.start() if m else len(text)
        while pos < end and text[pos].isspace():
            pos += 1
        while end > pos and text[end - 1].isspace():
            end -= 1
        if pos < end and end - pos <= MAX_SENTENCE_CHARS:
            result.append((pos, end))
        if m:
            pos = m.end()
    return result


def choose(context, question, arm):
    """Pick only one exact sentence range. No candidate can use gold or other passages."""
    if arm not in ARMS:
        raise ValueError("unknown_witness_arm")
    query = sorted(tokens(question))
    spans = sentence_ranges(context)
    if not query or not spans:
        return None
    words = [tokens(context[lo:hi]) for lo, hi in spans]
    weights = {q: 1 + log((1 + len(words)) / (1 + sum(q in w for w in words)))
               for q in query}
    if arm == "literal":
        weights = dict.fromkeys(query, 1)
    total = sum(weights.values())
    scores = [sum(weights[q] for q in query if q in w) / total for w in words]
    order = sorted(range(len(spans)), key=lambda i: (-scores[i], spans[i][1] - spans[i][0], spans[i][0]))
    best = order[0]
    score = scores[best]
    if score <= 0:
        return None
    if arm == "distinctive_contrast":
        # Penalize competing sentences; high lexical repetition alone cannot
        # serve as a high-confidence positive. No fitted weights or semantics.
        runner_up = scores[order[1]] if len(order) > 1 else 0
        score *= .5 + .5 * (scores[best] - runner_up)
    return Witness(*spans[best], min(max(score, 0), 1))


def groups(articles):
    ordered = sorted(articles, key=lambda a: digest(a["title"].encode()))
    if len(ordered) < SCOPES["holdout"][1] or len({a["title"] for a in ordered}) != len(ordered):
        raise ValueError("pquad_group_scope_invalid")
    splits = {key: ordered[lo:hi] for key, (lo, hi) in SCOPES.items()}
    # A title-disjoint split is insufficient if text is duplicated. Check
    # every included paragraph against prior-selected and other split.
    seen = set()
    for key, selected in splits.items():
        current = {digest(p["context"].encode()) for a in selected for p in a["paragraphs"][:PARAGRAPHS]}
        if seen & current:
            raise ValueError("pquad_cross_split_context_overlap")
        seen.update(current)
    return splits


def cases(selected):
    """Fix selection by title/paragraph/qid, never by answerability or outcome."""
    result, seen = [], set()
    for a in selected:
        group = digest(a["title"].encode())
        for j, p in enumerate(a["paragraphs"][:PARAGRAPHS]):
            ctx = p["context"]
            for q in sorted(p["qas"], key=lambda q: q["id"])[:QUESTIONS]:
                ident = str(q["id"])
                if ident in seen or type(q["is_impossible"]) is not bool:
                    raise ValueError("invalid_reference_case")
                seen.add(ident)
                impossible = q["is_impossible"]
                spans = set()
                if not impossible:
                    for ans in q["answers"]:
                        begin, value = ans["answer_start"], ans["text"]
                        if (type(begin) is int and isinstance(value, str) and value
                                and 0 <= begin < begin + len(value) <= len(ctx)
                                and ctx[begin:begin + len(value)] == value):
                            spans.add((begin, begin + len(value)))
                result.append({"id": ident, "group": group, "paragraph": j,
                               "context": ctx, "question": q["question"],
                               "impossible": impossible, "spans": tuple(sorted(spans))})
    return result


def grade(case, proposed, cutoff):
    if not case["impossible"] and not case["spans"]:
        # Do not silently drop an unmapped reference or treat it as no-answer.
        return "reference_unmapped"
    selected = proposed if proposed and cutoff is not None and proposed.score > cutoff else None
    if selected is None:
        return "correct_abstention" if case["impossible"] else "false_abstention"
    if case["impossible"]:
        return "false_answer"
    if any(selected.start <= start < end <= selected.end for start, end in case["spans"]):
        return "witness_match"
    return "wrong_witness"


def evaluate(rows, cutoff, *, details=False):
    counts = Counter()
    result = []
    chosen_chars = []
    selected_count = 0
    positive_count = 0
    negative_count = 0
    oracle = 0
    for case, proposal in rows:
        outcome = grade(case, proposal, cutoff)
        counts[outcome] += 1
        selected = proposal if proposal and cutoff is not None and proposal.score > cutoff else None
        if selected is not None:
            selected_count += 1
            chosen_chars.append((selected.end - selected.start) / max(1, len(case["context"])))
        if case["impossible"]:
            negative_count += 1
        else:
            positive_count += 1
            if any(lo <= start < end <= hi for lo, hi in sentence_ranges(case["context"])
                   for start, end in case["spans"]):
                oracle += 1
        if details:
            # Public upstream qid and hashes / offsets only. No question,
            # passage, answer, title, raw quote or model output.
            result.append({"id": case["id"], "group_sha256": case["group"],
                           "paragraph": case["paragraph"],
                           "gold_span_count": len(case["spans"]),
                           "impossible": case["impossible"], "outcome": outcome,
                           "candidate": [proposal.start, proposal.end, round(proposal.score, 8)] if proposal else None,
                           "selected": selected is not None})
    good = counts["witness_match"]
    bad = counts["wrong_witness"] + counts["false_answer"]
    abst = counts["correct_abstention"]
    scorable = len(rows) - counts["reference_unmapped"]
    metrics = {"total": len(rows), "scorable": scorable, "positive": positive_count,
               "negative": negative_count, "sentence_oracle_positive": oracle,
               "selected": selected_count, "witness_match": good,
               "correct_abstention": abst, "wrong_witness": counts["wrong_witness"],
               "false_answer": counts["false_answer"], "false_abstention": counts["false_abstention"],
               "reference_unmapped": counts["reference_unmapped"], "unsupported": bad,
               "matches": good + abst,
               "witness_precision": good / (good + bad) if good + bad else None,
               "match_rate": (good + abst) / scorable if scorable else None,
               "mean_selected_context_fraction": sum(chosen_chars) / len(chosen_chars) if chosen_chars else None}
    if details:
        metrics["cases"] = result
    return metrics


def rank_cases(data, arm):
    return [(c, choose(c["context"], c["question"], arm)) for c in data]


def calibrate(rows):
    # Fixed conservative objective: minimum unsupported witnesses, then
    # maximum correct positive witnesses; equal outcomes prefer lower cutoff.
    grid = [(cutoff, evaluate(rows, cutoff)) for cutoff in GRID]
    cutoff, metrics = min(grid, key=lambda item: (item[1]["unsupported"], -item[1]["witness_match"],
                                                   float("inf") if item[0] is None else item[0]))
    return {"cutoff": cutoff, "dev": metrics, "grid": [
        {"cutoff": c, "unsupported": m["unsupported"], "witness_match": m["witness_match"],
         "correct_abstention": m["correct_abstention"], "false_abstention": m["false_abstention"]}
        for c, m in grid]}


def run(articles):
    start = perf_counter()
    splits = groups(articles)
    dev = cases(splits["dev"])
    if not any(c["impossible"] for c in dev) or not any(c["spans"] for c in dev):
        raise ValueError("dev_requires_positive_and_negative")
    frozen = {arm: calibrate(rank_cases(dev, arm)) for arm in ARMS}
    freeze_sha = digest(json.dumps(frozen, sort_keys=True, separators=(",", ":")).encode())
    # Freeze all cutoffs before constructing or scoring holdout questions.
    held = cases(splits["holdout"])
    if not any(c["impossible"] for c in held) or not any(c["spans"] for c in held):
        raise ValueError("holdout_requires_positive_and_negative")
    if set(c["id"] for c in dev) & set(c["id"] for c in held):
        raise ValueError("pquad_cross_split_question_overlap")
    measured = {arm: evaluate(rank_cases(held, arm), frozen[arm]["cutoff"], details=True) for arm in ARMS}
    return {"schema": "q04-pquad-witness.v1", "source": SOURCE, "scope": "passage-local witness selection and abstention; not generated answer, corpus-wide no-answer, scientific or official G2",
            "selection": {"title_sha256_sorted_half_open": SCOPES, "first_paragraphs": PARAGRAPHS,
                          "first_qids_per_paragraph": QUESTIONS,
                          "groups": {k: [digest(a["title"].encode()) for a in v] for k, v in splits.items()},
                          "prior_062_groups_excluded": 16, "official_test_accessed": False},
            "frozen_sha256": freeze_sha, "frozen": frozen, "holdout": measured,
            "elapsed_seconds": perf_counter() - start, "model_loaded": False, "api_dispatches": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    receipt = run(read_source(args.dataset))
    args.receipt.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"frozen_sha256": receipt["frozen_sha256"],
                      "dev": {k: {"cutoff": v["cutoff"], **v["dev"]} for k, v in receipt["frozen"].items()},
                      "holdout": {k: {a: b for a, b in v.items() if a != "cases"} for k, v in receipt["holdout"].items()},
                      "elapsed_seconds": receipt["elapsed_seconds"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
