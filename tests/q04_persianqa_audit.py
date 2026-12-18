"""Private, metadata-only intake of a new QA reference; no model or network."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import unicodedata

SOURCE = {
    "repository": "sajjjadayobi/PersianQA",
    "revision": "ba4806eb7894b1e78e214e16e7e717840c129450",
    "path": "dataset/pqa_train.json",
    "git_blob": "3a2554fe104bc536efae0571ac408a3a75e28e61",
    "sha256": "bc46d666925a9bf3956f2330c06a069e7311e523feac22905191fa3d61bf4b48",
    "bytes": 5269074,
}
PRIOR = {
    "path": "PQuAD Validation",
    "git_blob": "e1f5675030a792de861b1d04ec290655ed03ca2c",
    "sha256": "56bda77e921c233236ce960c12ac6d99aa6a4a6d7706573e885842d37ab67396",
    "bytes": 3487669,
}
CALIBRATION_GROUPS = HOLDOUT_GROUPS = 16
POLICY = "q04-persianqa-private-audit-v1"
TRANS = str.maketrans("يىكۀةؤإأٱ۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "ییکههوااا01234567890123456789")


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read_pinned(path, pin):
    raw = Path(path).read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if (len(raw), hashlib.sha256(raw).hexdigest(), blob) != (
            pin["bytes"], pin["sha256"], pin["git_blob"]):
        raise ValueError("input pin mismatch")
    return json.loads(raw)["data"]


def norm(text):
    text = unicodedata.normalize("NFKC", text).translate(TRANS).casefold()
    text = "".join(c for c in text if unicodedata.category(c) != "Mn" and c != "ـ")
    return " ".join(re.findall(r"[^\W_]+", text, re.UNICODE))


def shingles(text):
    words = text.split()
    return frozenset(tuple(words[i:i + 5]) for i in range(len(words) - 4))


@dataclass
class Passage:
    title: str
    context: str
    qas: list
    normalized: str
    grams: frozenset

    @property
    def key(self):
        return digest(canonical([self.title, self.normalized]))


def passages(data):
    out = []
    identifiers = set()
    for article in data:
        title = norm(article["title"])
        if not title:
            raise ValueError("empty title")
        for p in article["paragraphs"]:
            context = p["context"]
            normalized = norm(context)
            if not normalized:
                raise ValueError("empty context")
            for q in p["qas"]:
                qid = q["id"]
                if not isinstance(qid, (str, int)) or str(qid) in identifiers:
                    raise ValueError("invalid or duplicate case ID")
                identifiers.add(str(qid))
            out.append(Passage(title, context, p["qas"], normalized, shingles(normalized)))
    return out


class Index:
    def __init__(self):
        self.by_hash = defaultdict(list)
        self.by_gram = defaultdict(list)
        self.grams = {}

    def add(self, i, passage):
        self.by_hash[digest(passage.normalized)].append(i)
        self.grams[i] = passage.grams
        for gram in passage.grams:
            self.by_gram[gram].append(i)

    def matches(self, passage):
        exact = set(self.by_hash.get(digest(passage.normalized), ()))
        hits = Counter(i for gram in passage.grams for i in self.by_gram.get(gram, ()))
        near = set()
        for i, shared in hits.items():
            n, m = len(passage.grams), len(self.grams[i])
            if shared >= 12 and (shared * 5 >= 3 * min(n, m) or shared * 10 >= 3 * (n + m - shared)):
                near.add(i)
        return exact, near - exact


def make_split(source, prior, calibration_groups=CALIBRATION_GROUPS, holdout_groups=HOLDOUT_GROUPS):
    """Only title, context, question and ID are accessed; labels stay unread."""
    old, new = passages(prior), passages(source)
    old_titles = {p.title for p in old}
    old_questions = {digest(norm(q["question"])) for p in old for q in p.qas}
    old_index, new_index = Index(), Index()
    for i, p in enumerate(old):
        old_index.add(i, p)
    parents = list(range(len(new)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    def union(a, b):
        a, b = root(a), root(b)
        parents[max(a, b)] = min(a, b)

    first_title = {}
    passage_reasons = {}
    internal_exact = internal_near = 0
    for i, p in enumerate(new):
        if p.title in first_title:
            union(i, first_title[p.title])
        first_title.setdefault(p.title, i)
        exact, near = new_index.matches(p)
        internal_exact += bool(exact)
        internal_near += bool(near)
        for j in exact | near:
            union(i, j)
        new_index.add(i, p)
        exact, near = old_index.matches(p)
        reasons = []
        if p.title in old_titles:
            reasons.append("prior_title")
        if exact:
            reasons.append("prior_exact_context")
        if near:
            reasons.append("prior_near_context")
        passage_reasons[i] = reasons

    groups = defaultdict(list)
    for i in range(len(new)):
        groups[root(i)].append(i)
    group_reasons = {r: set(reason for i in ids for reason in passage_reasons[i])
                     for r, ids in groups.items()}
    duplicates = Counter(digest(norm(q["question"])) for p in new for q in p.qas)
    retained = {}
    exclusions = Counter()
    for r, ids in groups.items():
        cases = []
        for i in ids:
            p = new[i]
            for q in p.qas:
                qhash = digest(norm(q["question"]))
                if group_reasons[r]:
                    exclusions["prior_group_overlap"] += 1
                elif not norm(q["question"]):
                    exclusions["source_empty_normalized_question"] += 1
                elif qhash in old_questions:
                    exclusions["prior_question_overlap"] += 1
                elif duplicates[qhash] > 1:
                    exclusions["source_repeated_question"] += 1
                else:
                    cases.append((p, q))
        if cases:
            key = digest(canonical(sorted(new[i].key for i in ids)))
            if key in retained:
                raise ValueError("duplicate group key")
            retained[key] = cases
    keys = sorted(retained, key=lambda key: digest(POLICY + ":" + key))
    if len(keys) < calibration_groups + holdout_groups:
        raise ValueError("insufficient distinct eligible groups")
    subsets = {
        "calibration": keys[:calibration_groups],
        "holdout": keys[calibration_groups:calibration_groups + holdout_groups],
        "reserved": keys[calibration_groups + holdout_groups:],
    }
    # Member identities are hashes, not the corpus, title or question text.
    manifest = {
        name: [{"group": k, "cases": sorted(
            digest(canonical([p.key, str(q["id"]), digest(norm(q["question"]))]))
            for p, q in retained[k])} for k in ks]
        for name, ks in subsets.items()
    }
    counts = {name: {"groups": len(ks), "cases": sum(len(retained[k]) for k in ks)}
              for name, ks in subsets.items()}
    audit = {
        "source_articles": len(source), "source_passages": len(new),
        "source_questions": sum(len(p.qas) for p in new),
        "source_normalized_titles": len(first_title),
        "source_component_groups": len(groups),
        "prior_articles": len(prior), "prior_passages": len(old),
        "prior_questions_screened": sum(len(p.qas) for p in old),
        "passages_matching_prior": dict(Counter(reason for rs in passage_reasons.values() for reason in rs)),
        "groups_matching_prior": dict(Counter(reason for rs in group_reasons.values() for reason in rs)),
        "excluded_prior_groups": sum(bool(rs) for rs in group_reasons.values()),
        "within_source_passages_matching_earlier_exact": internal_exact,
        "within_source_passages_matching_earlier_near": internal_near,
        "case_exclusions_exclusive": dict(exclusions),
        "partitions": counts,
    }
    if sum(exclusions.values()) + sum(x["cases"] for x in counts.values()) != audit["source_questions"]:
        raise ValueError("case accounting mismatch")
    return audit, manifest, {n: [pair for k in ks for pair in retained[k]] for n, ks in subsets.items()}


def label_status(context, qa):
    flag = qa.get("is_impossible")
    answers = qa.get("answers")
    if type(flag) is not bool or not isinstance(answers, list):
        return "invalid_schema"
    if flag:
        return "negative_valid" if not answers else "negative_conflicting_gold"
    if not answers:
        return "positive_no_gold"
    for a in answers:
        if not isinstance(a, dict):
            return "positive_invalid_span"
        text, start = a.get("text"), a.get("answer_start")
        if (not isinstance(text, str) or not text.strip() or type(start) is not int
                or start < 0 or start + len(text) > len(context)
                or context[start:start + len(text)] != text):
            return "positive_invalid_span"
        if "answer_end" in a and a["answer_end"] != start + len(text):
            return "positive_conflicting_end"
    return "positive_valid"


def run(source_path, prior_path, output):
    audit, manifest, split = make_split(read_pinned(source_path, SOURCE), read_pinned(prior_path, PRIOR))
    frozen = digest(canonical({"policy": POLICY, "source": SOURCE, "prior": PRIOR, "membership": manifest}))
    # Membership is frozen without gold; access only calibration labels.
    labels = Counter(label_status(p.context, q) for p, q in split["calibration"])
    receipt = {
        "policy": POLICY, "source": SOURCE, "prior": PRIOR, "audit": audit,
        "membership_sha256": frozen,
        "calibration_label_status": dict(labels),
        "holdout_gold_accessed": False, "reserved_gold_accessed": False,
        "publisher_test_downloaded": False, "model_run": False,
        "scope": "private source and lexical overlap audit only; no scientific acceptance",
        "lexical_policy": "normalized title/exact context/5-word shingles >=12 shared and containment >=0.6 or Jaccard >=0.3; duplicate normalized questions excluded",
        "limitations": ["prior PQuAD Validation only; no PQuAD Train/Test or model pretraining audit",
                        "lexical filter is not semantic independence proof",
                        "no dataset redistribution or production rights asserted"],
    }
    Path(output).write_text(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--prior", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    run(args.source, args.prior, args.output)
