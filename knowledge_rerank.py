"""Cross-encoder reranking without changing retrieval membership or locators."""

from math import isfinite


def rerank(question, candidates, score_pairs, top_k, *, passage_for=lambda c: c.quote):
    candidates = tuple(candidates)
    if type(top_k) is not int or top_k < 1:
        raise ValueError("rerank requires a positive top_k")
    if len({chunk.id for chunk, _ in candidates}) != len(candidates):
        raise ValueError("rerank requires distinct candidate IDs")
    if not candidates:
        return []
    scores = list(score_pairs([(question, passage_for(chunk)) for chunk, _ in candidates]))
    if len(scores) != len(candidates) or any(not isfinite(score) for score in scores):
        raise ValueError("reranker returned invalid scores")
    order = sorted(range(len(scores)), key=lambda index: (-scores[index], index))
    return [(candidates[index][0], float(scores[index])) for index in order[:top_k]]


def table_passage_for(membership):
    """Use a real linked header for scoring only, never modify the returned witness."""
    from table_context import role, ROW, header_map, linked_header
    headers = header_map(membership)

    def passage(chunk):
        if role(chunk) != ROW:
            return chunk.quote
        header = linked_header(chunk, headers)
        if header is None:
            raise ValueError("invalid_table_header_link")
        return header.quote + "\n" + chunk.quote
    return passage


RERANK_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
RERANK_REPO = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
RERANK_FILES = frozenset(("config.json", "model.safetensors", "sentencepiece.bpe.model",
                         "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json"))
WEIGHT_SHA = "5daeca2481a76b5976a2bdc32f0a78532b6716da4f8cd3ff59460ef8d2f359b4"


def load_reranker(path, pins=None):
    """Only vetted safetensors/config/tokenizer files, no downloads or remote code."""
    from pathlib import Path
    from hashlib import file_digest
    import json
    from factory_validation import verify_encoder_pins
    from light_runtime import configure_torch
    path = Path(path)
    if pins is None:
        pin_file = Path(__file__).resolve().parent / "docs/m00/reranker-snapshot.sha256"
        pins = pin_file.read_text() if pin_file.is_file() else ""
    rows = [line.split(maxsplit=1) for line in pins.splitlines() if line.strip()]
    if any(len(row) != 2 for row in rows):
        raise ValueError("reranker_pins_unavailable")
    hashes = {name: digest for digest, name in rows}
    if (len(rows) != len(RERANK_FILES) or set(hashes) != RERANK_FILES
            or hashes["model.safetensors"] != WEIGHT_SHA):
        raise ValueError("reranker_pins_unavailable")
    # Reject alternate weights, tokenizer configuration and executable files.
    if {p.name for p in path.iterdir() if p.name != ".cache"} != RERANK_FILES:
        raise ValueError("reranker_files_unexpected")
    verify_encoder_pins(path, RERANK_REVISION, pins)
    torch = configure_torch()
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    tokenizer = AutoTokenizer.from_pretrained(str(path.resolve()), local_files_only=True,
                                              trust_remote_code=False, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(str(path.resolve()),
                local_files_only=True, trust_remote_code=False, use_safetensors=True).eval()
    if model.config.num_labels != 1:
        raise ValueError("reranker_invalid_output")
    return lambda pairs: score_local_pairs(tokenizer, model, pairs, torch)


def score_local_pairs(tokenizer, model, pairs, torch, *, limit=512, batch_size=4):
    """Validate all pairs before inference. No silently truncated candidate."""
    from light_runtime import checkpoint
    pairs = tuple(pairs)
    if len(pairs) > 20:
        raise ValueError("reranker_candidate_limit")
    for q, p in pairs:
        if len(q)+len(p) > 65536 or len(tokenizer(q, p, add_special_tokens=True,
                          truncation=False, verbose=False)["input_ids"]) > limit:
            raise ValueError("reranker_pair_too_long")
    scores = []
    with torch.inference_mode():
        for i in range(0, len(pairs), batch_size):
            checkpoint()
            batch = pairs[i:i+batch_size]
            inputs = tokenizer([q for q, _ in batch], [p for _, p in batch],
                               padding=True, truncation=False, return_tensors="pt")
            if inputs["input_ids"].shape[1] > limit:
                raise ValueError("reranker_pair_too_long")
            scores.extend(model(**inputs).logits.reshape(-1).tolist())
    return scores
