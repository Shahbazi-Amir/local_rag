"""One fixed semantic no-answer / exact-span probe on the last reserved PQuAD groups.

Acquisition is explicitly separate from unprivileged kernel-isolated inference.
No API inference, product integration, QA model fine tuning, or official Test access.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from hashlib import file_digest, sha1
from math import isfinite
from pathlib import Path
import json
import os
import re
import resource
import sys
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from qa_span import SpanProposal, best_span
from q04_pquad_semantic_selection import prepare_reserved, load_cases
from q04_pquad_witness import SOURCE, digest, read_source
from check_q06_offline_install import prove_isolation

REPO = "deutsche-telekom/bert-multi-english-german-squad2"
REVISION = "5111b462dee79e37b10425b7d5b4bd5eafa8e7fd"
MODEL_SHA = "7170abfaf3aa3199b477ebe51eea4d2f123ef8563917041ece7c567060ac1399"
LICENSE = "mit"
MAX_MODEL_BYTES = 800 * 1024**2
SMALL_MAX = 4 * 1024**2
WEIGHT = "model.safetensors"
REQUIRED = {"README.md", "config.json", WEIGHT, "vocab.txt", "tokenizer_config.json", "special_tokens_map.json"}
ALLOWED = REQUIRED | {"tokenizer.json"}
DATA_URL = f"https://raw.githubusercontent.com/{SOURCE['repository']}/{SOURCE['revision']}/{SOURCE['path']}"
META_URL = f"https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true"
MAX_TOKENS, STRIDE, MAX_WINDOWS, MAX_ANSWER = 512, 96, 8, 24
GRID = (0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32, None)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def file_sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def hex_value(value, count):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{" + str(count) + "}", value) is not None


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch_fixed(url, limit, timeout=30):
    """Only public pinned, same-host HTTPS acquisition, no token/data upload."""
    req = Request(url, headers={"User-Agent": "local-rag-research/semantic-qa"})
    with urlopen(req, timeout=timeout) as response:
        original, final = urlsplit(url), urlsplit(response.geturl())
        require(original.scheme == final.scheme == "https" and original.netloc == final.netloc,
                "unexpected_acquisition_redirect")
        raw = response.read(limit + 1)
    require(len(raw) <= limit, "acquisition_size_limit")
    return raw


def validate_metadata(info):
    require(info.get("sha") == REVISION and info.get("id") == REPO, "candidate_revision_mismatch")
    require((info.get("cardData") or {}).get("license") == LICENSE, "candidate_license_mismatch")
    require(info.get("pipeline_tag") == "question-answering", "candidate_pipeline_mismatch")
    entries = [f for f in info.get("siblings", []) if f.get("rfilename") in ALLOWED]
    files = {f["rfilename"]: f for f in entries}
    require(len(files) == len(entries) and REQUIRED <= set(files), "candidate_missing_or_duplicate_files")
    pinned = {}
    for name in sorted(files):
        f = files[name]
        size = f.get("size")
        require(type(size) is int and 0 < size <= (MAX_MODEL_BYTES if name == WEIGHT else SMALL_MAX),
                "candidate_file_size_invalid")
        if name == WEIGHT:
            lfs = f.get("lfs") or {}
            require(lfs.get("sha256") == MODEL_SHA and lfs.get("size") == size, "candidate_weight_pin_mismatch")
            pinned[name] = {"bytes": size, "sha256": MODEL_SHA}
        else:
            require(not f.get("lfs") and hex_value(f.get("blobId"), 40), "candidate_small_blob_unverified")
            pinned[name] = {"bytes": size, "git_blob": f["blobId"]}
    require(sum(f["bytes"] for f in pinned.values()) <= MAX_MODEL_BYTES, "candidate_size_limit")
    return {"repository": REPO, "revision": REVISION, "license": LICENSE,
            "pipeline": "question-answering", "files": pinned,
            "total_bytes": sum(f["bytes"] for f in pinned.values()),
            "weight_sha256": MODEL_SHA, "provenance": "HF pinned revision API; observed main safetensors SHA independently pinned before download"}


def verified_file(path, pin):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == pin["bytes"],
            "candidate_file_pin_size_or_type")
    if "sha256" in pin:
        sha = file_sha(path)
        require(sha == pin["sha256"], "candidate_file_sha256_mismatch")
    else:
        raw = path.read_bytes()
        require(sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == pin["git_blob"],
                "candidate_small_git_blob_mismatch")
        sha = digest(raw)
    return sha


def verify_small_files(folder, pins):
    observed = {}
    for name in sorted(set(pins) - {WEIGHT}):
        observed[name] = verified_file(folder / name, pins[name])
    card = (folder / "README.md").read_text(encoding="utf-8").casefold()
    compact = re.sub(r"\s+", "", card)
    require("squad2.0" in compact and "dequad" in compact and "bert-base-multilingual-cased" in card
            and "training" in card, "candidate_training_card_unverified")
    config = json.loads((folder / "config.json").read_text())
    require(config.get("model_type") == "bert"
            and "BertForQuestionAnswering" in config.get("architectures", [])
            and type(config.get("max_position_embeddings")) is int
            and config["max_position_embeddings"] >= MAX_TOKENS and not config.get("auto_map"),
            "candidate_configuration_unverified")
    return observed


def preflight(work):
    work.mkdir(parents=True, exist_ok=True)
    require(not (work / "semantic-preflight.json").exists(), "preflight_already_exists")
    receipt = validate_metadata(json.loads(fetch_fixed(META_URL, 1_000_000)))
    write_json(work / "semantic-preflight.json", receipt)
    print("SEMANTIC_QA_PREFLIGHT " + json.dumps(receipt), flush=True)
    # Fetch only the previously pinned validation file, not train or test.
    raw = fetch_fixed(DATA_URL, SOURCE["bytes"])
    require(len(raw) == SOURCE["bytes"] and digest(raw) == SOURCE["sha256"], "validation_digest_mismatch")
    path = work / "validation.json"
    path.write_bytes(raw)
    read_source(path)  # includes exact Git blob identity
    print("SEMANTIC_QA_DATA " + json.dumps({"source": SOURCE, "verified": True}), flush=True)


def validate_preflight(pre):
    pins = pre.get("files", {})
    require(pre.get("repository") == REPO and pre.get("revision") == REVISION
            and pre.get("license") == LICENSE and pre.get("pipeline") == "question-answering"
            and REQUIRED <= set(pins) <= ALLOWED and pins[WEIGHT].get("sha256") == MODEL_SHA,
            "invalid_preflight_receipt")
    require(all(type(p.get("bytes")) is int and 0 < p["bytes"] <=
                (MAX_MODEL_BYTES if name == WEIGHT else SMALL_MAX)
                and (name == WEIGHT or hex_value(p.get("git_blob"), 40))
                for name, p in pins.items()), "invalid_preflight_file_pin")
    require(sum(p["bytes"] for p in pins.values()) <= MAX_MODEL_BYTES, "invalid_preflight_total_size")
    return pins


def acquire(work):
    from huggingface_hub import hf_hub_download
    pre = json.loads((work / "semantic-preflight.json").read_text())
    pins = validate_preflight(pre)
    folder = work / "model" / REVISION
    require(not folder.exists(), "candidate_cache_already_exists")
    folder.mkdir(parents=True)
    for name in sorted(set(pins) - {WEIGHT}):
        hf_hub_download(REPO, filename=name, revision=REVISION, local_dir=folder, token=False)
    observed = verify_small_files(folder, pins)
    # Only after card and config verification is the large object fetched.
    hf_hub_download(REPO, filename=WEIGHT, revision=REVISION, local_dir=folder, token=False)
    observed[WEIGHT] = verified_file(folder / WEIGHT, pins[WEIGHT])
    require({x.name for x in folder.iterdir() if x.name != ".cache"} == set(pins),
            "candidate_unexpected_files")
    manifest = {**pre, "observed_sha256": observed,
                "training_card": "Publisher reports English SQuAD 2.0 plus German deQuAD 2.0; no Persian quality or pretraining disjointness claim",
                "verification": "exact pinned LFS weight hash, Git blob for all allowed small files, card/config verified"}
    write_json(work / "semantic-model.json", manifest)
    print("SEMANTIC_QA_MODEL " + json.dumps(manifest), flush=True)


def load_model(work):
    import torch
    from transformers import AutoModelForQuestionAnswering, AutoTokenizer
    manifest = json.loads((work / "semantic-model.json").read_text())
    pins = validate_preflight(manifest)
    folder = work / "model" / REVISION
    require({x.name for x in folder.iterdir() if x.name != ".cache"} == set(pins),
            "candidate_directory_mismatch")
    observed = verify_small_files(folder, pins)
    observed[WEIGHT] = verified_file(folder / WEIGHT, pins[WEIGHT])
    require(observed == manifest.get("observed_sha256"), "candidate_observed_hash_mismatch")
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    tokenizer = AutoTokenizer.from_pretrained(str(folder), local_files_only=True,
                                              trust_remote_code=False, use_fast=True)
    model, loading = AutoModelForQuestionAnswering.from_pretrained(str(folder), local_files_only=True,
            trust_remote_code=False, use_safetensors=True, output_loading_info=True)
    require(tokenizer.is_fast and model.config.model_type == "bert" and model.config.num_labels == 2,
            "candidate_loaded_contract")
    require(not loading.get("missing_keys") and not loading.get("mismatched_keys")
            and not loading.get("error_msgs") and not loading.get("unexpected_keys"),
            "candidate_incomplete_or_unexpected_weights")
    return manifest, model.eval(), tokenizer, torch


@dataclass(frozen=True)
class Inference:
    proposal: SpanProposal | None
    windows: int
    tokens: int
    status: str
    seconds: float


def choose_window(proposals):
    """One exact original-offset span, largest window-local CLS margin."""
    good = [p for p in proposals if p is not None]
    return max(good, key=lambda p: (p.margin, -(p.end - p.start), -p.start)) if good else None


def infer(model, tokenizer, torch, context, question):
    started = perf_counter()
    if len(context) + len(question) > 65536:
        return Inference(None, 0, 0, "input_char_limit", perf_counter() - started)
    question_tokens = tokenizer(question, add_special_tokens=False)["input_ids"]
    if len(question_tokens) + 3 + STRIDE >= MAX_TOKENS:
        return Inference(None, 0, 0, "question_token_limit", perf_counter() - started)
    enc = tokenizer(question, context, truncation="only_second", max_length=MAX_TOKENS,
                    stride=STRIDE, return_overflowing_tokens=True, return_offsets_mapping=True,
                    padding=True, return_tensors="pt")
    windows = int(enc["input_ids"].shape[0])
    if not 1 <= windows <= MAX_WINDOWS:
        return Inference(None, windows, 0, "window_limit", perf_counter() - started)
    seqs = [enc.sequence_ids(i) for i in range(windows)]
    offsets = enc.pop("offset_mapping").tolist()
    mapping = enc.pop("overflow_to_sample_mapping").tolist()
    require(mapping == [0] * windows, "candidate_window_mapping_invalid")
    token_count = int(enc["attention_mask"].sum().item())
    for i, ids in enumerate(enc["input_ids"].tolist()):
        require(ids[0] == tokenizer.cls_token_id and seqs[i][0] is None
                and ids.count(tokenizer.cls_token_id) == 1, "candidate_cls_invalid")
    candidates = []
    # Bound tensors per forward; all windows are processed, no hidden truncation.
    with torch.inference_mode():
        for begin in range(0, windows, 2):
            end = min(windows, begin + 2)
            out = model(**{name: value[begin:end] for name, value in enc.items()})
            starts, ends = out.start_logits.tolist(), out.end_logits.tolist()
            for j in range(begin, end):
                p = best_span(context, [tuple(x) for x in offsets[j]], seqs[j], starts[j-begin], ends[j-begin],
                              context_sequence=1, cls_index=0, max_answer_tokens=MAX_ANSWER)
                if p is not None:
                    require(context[p.start:p.end] == p.text, "candidate_offset_mismatch")
                candidates.append(p)
    chosen = choose_window(candidates)
    return Inference(chosen, windows, token_count, "scored" if chosen else "no_span",
                     perf_counter() - started)


def canonical(text):
    # Secondary text-EM only; no unit, sign, decimal point or punctuation removal.
    from unicodedata import decimal
    return " ".join("".join(str(decimal(c)) if c.isdecimal() else c for c in text)
                    .replace("\u200c", " ").replace("ي", "ی").replace("ك", "ک").split())


def selected(result, cutoff, *, ungated=False):
    p = result.proposal
    return p if p is not None and (ungated or (cutoff is not None and p.margin > cutoff)) else None


def grade(case, result, cutoff, *, ungated=False):
    if not case["impossible"] and not case["spans"]:
        return "reference_unmapped", False
    p = selected(result, cutoff, ungated=ungated)
    if p is None:
        return ("correct_abstention" if case["impossible"] else "false_abstention"), False
    require(isfinite(p.margin) and 0 <= p.start < p.end <= len(case["context"])
            and case["context"][p.start:p.end] == p.text, "invalid_proposed_source_range")
    if case["impossible"]:
        return "false_answer", False
    em = canonical(p.text) in {canonical(case["context"][a:b]) for a, b in case["spans"]}
    return ("exact_span" if (p.start, p.end) in case["spans"] else "wrong_span"), em


def percentile(numbers, fraction):
    if not numbers:
        return None
    rows = sorted(numbers)
    pos = (len(rows)-1) * fraction
    lo = int(pos)
    hi = min(lo+1, len(rows)-1)
    return rows[lo] + (rows[hi]-rows[lo]) * (pos-lo)


def evaluate(rows, cutoff, *, details=False, ungated=False):
    counts, statuses = Counter(), Counter()
    secondary_em = 0
    cases = []
    windows = 0
    tokens = 0
    latency = []
    positive = sum(not c["impossible"] for c, _ in rows)
    negatives = len(rows) - positive
    for case, result in rows:
        outcome, em = grade(case, result, cutoff, ungated=ungated)
        counts[outcome] += 1
        statuses[result.status] += 1
        secondary_em += int(em)
        windows += result.windows
        tokens += result.tokens
        latency.append(result.seconds * 1000)
        if details:
            p = result.proposal
            cases.append({"id": case["id"], "group_sha256": case["group"], "paragraph": case["paragraph"],
                          "impossible": case["impossible"], "gold_span_count": len(case["spans"]),
                          "outcome": outcome, "text_em": em, "status": result.status,
                          "candidate": [p.start, p.end, round(p.margin, 8)] if p else None,
                          "selected": selected(result, cutoff, ungated=ungated) is not None,
                          "windows": result.windows, "tokens": result.tokens, "latency_ms": result.seconds*1000})
    unsupported = counts["wrong_span"] + counts["false_answer"]
    good = counts["exact_span"]
    abst = counts["correct_abstention"]
    scorable = len(rows) - counts["reference_unmapped"]
    metrics = {"total": len(rows), "scorable": scorable, "positive": positive, "negative": negatives,
               "exact_span": good, "text_em": secondary_em, "correct_abstention": abst,
               "wrong_span": counts["wrong_span"], "false_answer": counts["false_answer"],
               "false_abstention": counts["false_abstention"], "reference_unmapped": counts["reference_unmapped"],
               "unsupported": unsupported, "matches": good + abst,
               "answer_precision": good/(good+unsupported) if good+unsupported else None,
               "match_rate": (good+abst)/scorable if scorable else None,
               "inference_status": dict(statuses), "windows": windows, "tokens": tokens,
               "latency_p50_ms": percentile(latency, .5), "latency_p95_ms": percentile(latency, .95)}
    if details:
        metrics["cases"] = cases
    return metrics


def calibrate(rows):
    scans = [(cutoff, evaluate(rows, cutoff)) for cutoff in GRID]
    cutoff, metrics = min(scans, key=lambda pair: (pair[1]["unsupported"], -pair[1]["exact_span"],
                                                   float("inf") if pair[0] is None else pair[0]))
    return {"cutoff": cutoff, "metrics": metrics,
            "grid": [{"cutoff": c, "unsupported": m["unsupported"], "exact_span": m["exact_span"],
                      "correct_abstention": m["correct_abstention"], "false_abstention": m["false_abstention"]}
                     for c, m in scans]}


def score(cases, scorer):
    return [(c, scorer(c["context"], c["question"])) for c in cases]


def has_both_classes(cases):
    return any(c["impossible"] for c in cases) and any(c["spans"] for c in cases)


def evaluate_reserved(articles, scorer, model_pin, *, freeze_callback=None, ranges=None):
    plan, selection = prepare_reserved(articles, ranges=ranges)
    calibration = load_cases(plan["calibration"])
    require(has_both_classes(calibration), "calibration_requires_both_classes")
    cal_rows = score(calibration, scorer)
    measured = calibrate(cal_rows)
    frozen = {"model_pin": model_pin, "protocol": {"max_tokens": MAX_TOKENS, "stride": STRIDE,
              "max_windows": MAX_WINDOWS, "max_answer_tokens": MAX_ANSWER, "grid": GRID,
              "strict_offset_ground_truth": True, "calibration_rule": "min unsupported then max exact span then lowest cutoff"},
              "selection": selection, "calibration": measured}
    sha = digest(json.dumps(frozen, sort_keys=True, separators=(",", ":")).encode())
    if freeze_callback:
        freeze_callback({"frozen": frozen, "frozen_sha256": sha})
    # Holdout labels and inference only after cutoff and selected membership freeze.
    holdout = load_cases(plan["holdout"])
    require(has_both_classes(holdout), "holdout_requires_both_classes")
    held_rows = score(holdout, scorer)
    return {"schema": "q04-pquad-semantic.v1", "source": SOURCE, "frozen": frozen, "frozen_sha256": sha,
            "holdout": evaluate(held_rows, measured["cutoff"], details=True),
            "ungated_holdout_diagnostic": evaluate(held_rows, 0, ungated=True),
            "null_zero_holdout_diagnostic": evaluate(held_rows, 0),
            "scope": "exact answer span and no-answer relative to original passage, not scientific G2 or corpus-wide answer",
            "model_fine_tuned": False, "official_train_test_accessed": False, "api_dispatches": 0}


def run(work, host_namespace):
    started = perf_counter()
    isolation = prove_isolation(host_namespace)
    before = perf_counter()
    manifest, model, tokenizer, torch = load_model(work)
    load_seconds = perf_counter()-before
    articles = read_source(work / "validation.json")

    def freeze(rec):
        write_json(work / "semantic-calibration.json", rec)
        print("SEMANTIC_QA_FROZEN " + json.dumps({"sha256": rec["frozen_sha256"],
            "calibration": rec["frozen"]["calibration"]}), flush=True)

    def scorer(context, question):
        return infer(model, tokenizer, torch, context, question)

    pin = digest((work / "semantic-model.json").read_bytes())
    rec = evaluate_reserved(articles, scorer, pin, freeze_callback=freeze)
    rec.update({"model": manifest, "isolation": isolation, "model_load_seconds": load_seconds,
                "elapsed_seconds": perf_counter()-started,
                "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "torch": torch.__version__, "python": sys.version.split()[0], "threads": torch.get_num_threads()})
    write_json(work / "semantic-result.json", rec)
    print("SEMANTIC_QA_RESULT " + json.dumps({k:v for k,v in rec.items() if k not in ("frozen", "model", "holdout")}
                  | {"holdout": {k:v for k,v in rec["holdout"].items() if k!="cases"}}), flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "acquire", "run"))
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--host-namespace")
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    try:
        if args.action == "preflight":
            preflight(args.work)
        elif args.action == "acquire":
            acquire(args.work)
        else:
            require(bool(args.host_namespace), "host_namespace_required")
            run(args.work, args.host_namespace)
    except Exception as exc:
        # Keep a sanitized failure marker, not private file contents/credentials.
        err = {"stage": args.action, "status": "BLOCKED_OR_FAILED", "error_type": type(exc).__name__}
        if type(exc) is ValueError and re.fullmatch(r"[a-z0-9_]+", str(exc)):
            err["reason"] = str(exc)
        write_json(args.work / "semantic-failure.json", err)
        print("SEMANTIC_QA_FAILURE " + json.dumps(err), flush=True)
        raise


if __name__ == "__main__":
    main()
