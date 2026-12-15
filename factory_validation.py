"""Fail-closed checks for DF-01 originals, membership and E5 input length."""
from hashlib import file_digest
from pathlib import Path
import re
from unicodedata import normalize


def verify_private_file(root, relative, expected):
    root = Path(root).resolve()
    name = Path(relative)
    if name.is_absolute() or '..' in name.parts:
        raise ValueError('invalid_private_path')
    target = (root / name).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError('invalid_private_path')
    with target.open('rb') as stream:
        if file_digest(stream, 'sha256').hexdigest() != expected:
            raise ValueError('original_sha_mismatch')
    return target


def source_name(source, seen):
    name = source['name']
    if 'archive_name' in source:
        name = source['archive_name'] + '/' + name
    key = normalize('NFC', name).casefold()
    if key in seen:
        raise ValueError('duplicate_source_membership')
    seen.add(key)
    return name


def check_embedding_limits(embedder, inputs, check=None):
    """Reject an overlength passage instead of silently embedding a prefix.

    This is deliberately not a formula/table splitter: a human or a future
    structural adapter must choose safe boundaries for an oversized block.
    """
    tokenizer = getattr(embedder, 'tokenizer', None)
    limit = getattr(embedder, 'max_seq_length', None)
    if not callable(tokenizer) or type(limit) is not int or limit <= 0:
        raise ValueError('index_tokenizer_unavailable')
    seen = set()
    for passage in inputs:
        if check is not None:
            check()
        if passage in seen:
            continue
        seen.add(passage)
        if len(passage) > 65536:
            raise ValueError('embedding_block_too_long')
        tokens = tokenizer(passage, add_special_tokens=True, truncation=False,
                           return_attention_mask=False, return_token_type_ids=False,
                           verbose=False)['input_ids']
        if len(tokens) > limit:
            raise ValueError('embedding_block_too_long')


def has_unconverted_office_math(blocks):
    return any(
        (':office-math:' in block.get('part', '') and block.get("math_method") != "omml-safe-v1") or
        re.search(r'<(?:[\w.-]+:)?oMath(?:Para)?(?:\s|>)', block.get('text', '')) is not None
        for block in blocks
    )

def verify_encoder_pins(model, revision, pins, check=None):
    """Check the audited E5 identity before loading; HF cache blob symlinks are permitted."""
    model = Path(model)
    if model.name != revision:
        raise ValueError("encoder_revision_mismatch")
    for row in pins.splitlines():
        if not row.strip():
            continue
        expected, relative = row.split(maxsplit=1)
        if check:
            check()
        try:
            with (model / relative).open("rb") as stream:
                actual = file_digest(stream, "sha256").hexdigest()
        except OSError as exc:
            raise ValueError("encoder_file_missing") from exc
        if actual != expected:
            raise ValueError("encoder_sha_mismatch")


def table_passage_spans(embedder, text, *, check=None):
    """Keep fitting tables atomic; split oversized Markdown tables on whole rows.

    All returned ranges are exact, contiguous slices of the reviewed text.
    The header and separator stay together. No synthetic repeated headers,
    no partial rows, no guessed cell coordinates, and no truncation.
    A single oversized row fails closed, as do ambiguous table boundaries.
    """
    from document_conversion import DIVIDER
    from knowledge import normalize_persian
    from local_rag import normalize as encoder_normalize

    def fits(value):
        try:
            check_embedding_limits(embedder, ["passage: " + encoder_normalize(
                normalize_persian(value, "persian.v2").text)], check=check)
            return True
        except ValueError as exc:
            if str(exc) != "embedding_block_too_long":
                raise
            return False

    if fits(text):
        return [(0, len(text))]
    lines = text.splitlines(keepends=True)
    if (len(lines) < 3 or not DIVIDER.fullmatch(lines[1])
            or any("|" not in line or not line.strip() for line in lines)):
        raise ValueError("embedding_table_structure_unverified")
    units = [lines[0] + lines[1], *lines[2:]]
    spans = []
    start = end = 0
    for unit in units:
        if check:
            check()
        next_end = end + len(unit)
        # Limit the size of intermediate tokenizer calls as well.
        if end > start and not fits(text[start:next_end]):
            spans.append((start, end))
            start = end
        if start == end and not fits(unit):
            raise ValueError("embedding_table_row_too_long")
        end = next_end
    if end > start:
        spans.append((start, end))
    if end != len(text):
        raise ValueError("embedding_table_structure_unverified")
    return spans


def check_query_limits(embedder, question, normalization, check=None):
    """Check exactly the E5 input used by DenseIndex.search, not raw characters."""
    from knowledge import normalize_persian
    from local_rag import normalize as encoder_normalize

    value = normalize_persian(question, normalization).text
    if not value:
        raise ValueError("invalid_question")
    try:
        check_embedding_limits(embedder, ["query: " + encoder_normalize(value)], check=check)
    except ValueError as exc:
        if str(exc) == "embedding_block_too_long":
            raise ValueError("embedding_query_too_long") from exc
        raise


def _verify_gguf_file(path, pin, check=None):
    """Stream the audited weight, check exact format/size/SHA before native load."""
    import os
    import stat
    from hashlib import sha256

    if (type(pin.get("bytes")) is not int or pin["bytes"] <= 4
            or not re.fullmatch(r"[a-f0-9]{64}", pin.get("sha256", ""))):
        raise ValueError("gguf_pin_invalid")
    try:
        # HF blob symlinks are accepted only after resolving and hashing target.
        target = Path(path).resolve(strict=True)
        if not stat.S_ISREG(target.stat().st_mode):
            raise ValueError("gguf_file_invalid")
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size != pin["bytes"]:
                raise ValueError("gguf_size_mismatch")
            if stream.read(4) != b"GGUF":
                raise ValueError("gguf_format_mismatch")
            stream.seek(0)
            digest = sha256()
            while block := stream.read(1024**2):
                if check:
                    check()
                digest.update(block)
            after = os.fstat(stream.fileno())
            current = target.stat()
            identity = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
            if identity(before) != identity(after) or identity(before) != identity(current):
                raise ValueError("gguf_changed_during_verification")
            if digest.hexdigest() != pin["sha256"]:
                raise ValueError("gguf_sha_mismatch")
        return target
    except OSError as exc:
        raise ValueError("gguf_file_missing") from exc


def verify_local_gguf(path, check=None):
    import json
    manifest = json.loads((Path(__file__).resolve().parent / "packaging/model-manifest.json").read_bytes())
    return _verify_gguf_file(path, manifest["models"]["qwen"], check=check)


def load_pinned_gguf(path, *, check=None, **options):
    # No native import/parse before the exact public weight is verified.
    target = verify_local_gguf(path, check=check)
    from llama_cpp import Llama
    return Llama(model_path=str(target), **options)
