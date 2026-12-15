"""Version-bound chat history and shared local generation adapter."""

from contextlib import closing
from dataclasses import asdict
import json
import sqlite3

from generation import GenerationResult, adapt_pilot, adapt_multi_pilot, validate_result_evidence
from generation_context import select_local_context
from knowledge_versions import active_epoch, search_active


def local_candidate_limit(generate):
    """Only explicit local research profiles may widen the candidate pool."""
    limit = getattr(generate, "local_candidate_limit", 5)
    if type(limit) is not int or limit not in (5, 9):
        raise ValueError("invalid_local_candidate_limit")
    if limit != 5 and getattr(generate, "local_table_context", False) is not True:
        raise ValueError("expanded_candidates_require_local_backend")
    return limit


def local_backend(llm, model, *, multi=False, focused=False, candidate_limit=5):
    # Research options are explicit; CLI still uses the original single selector.
    if type(candidate_limit) is not int or candidate_limit not in (5, 9):
        raise ValueError("invalid_local_candidate_limit")
    if focused and not multi:
        raise ValueError("focused selector requires multi mode")
    generator = adapt_multi_pilot(llm, model, focused=focused) if multi else adapt_pilot(llm, model)

    def generate(question, hits, _version):
        context = select_local_context(llm, question, (chunk for chunk, _ in hits), multi=multi,
                                       focused=focused)
        if context.request is None:
            return GenerationResult("local", model, "no_evidence", (), "extractive")
        return generator.generate(context.request)

    generate.local_table_context = True
    generate.local_candidate_limit = candidate_limit
    return generate


def chat_turn(db_path, corpus, question, generate):
    limit = local_candidate_limit(generate)
    version, hits, epoch = search_active(db_path, corpus, question, top_k=limit, with_epoch=True,
                                         include_table_headers=getattr(generate, "local_table_context", False) is True)
    result = validate_result_evidence(generate(question, hits, version),
                                      (chunk for chunk, _ in hits))
    receipt = {"version_id": version, "question": question, "result": asdict(result)}
    if limit == 9:
        receipt["retrieval_profile"] = {"policy": "expanded-context.dev1", "mode": "sparse", "candidate_limit": limit}
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if active_epoch(db, corpus) != epoch:
            raise ValueError("active version changed during generation")
        db.execute("""CREATE TABLE IF NOT EXISTS chat_history_v1 (
                   seq INTEGER PRIMARY KEY, corpus TEXT NOT NULL, version TEXT NOT NULL,
                   receipt TEXT NOT NULL)""")
        db.execute("INSERT INTO chat_history_v1(corpus,version,receipt) VALUES (?,?,?)",
                   (corpus, version, json.dumps(receipt, ensure_ascii=False)))
    return receipt


def chat_history(db_path, corpus):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='chat_history_v1'").fetchone():
            return []
        rows = db.execute("""SELECT h.receipt FROM chat_history_v1 h
                             JOIN knowledge_active_v1 a ON a.corpus=h.corpus AND a.id=h.version
                             WHERE h.corpus=? ORDER BY h.seq DESC LIMIT 25""", (corpus,)).fetchall()
    return [json.loads(row[0]) for row in reversed(rows)]


def prune_inactive_history(db_path, corpus, through_sequence, *, dry_run=True):
    """Count or trim inactive-version chat receipts through an explicit sequence cutoff."""
    if (not isinstance(corpus, str) or not corpus.strip()
            or type(through_sequence) is not int or through_sequence < 1):
        raise ValueError("corpus and a positive history sequence are required")
    mode = "ro" if dry_run else "rw"
    with closing(sqlite3.connect(db_path.resolve().as_uri() + f"?mode={mode}", uri=True)) as db, db:
        db.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='chat_history_v1'").fetchone():
            return 0
        where = """WHERE corpus=? AND seq<=? AND EXISTS (
                       SELECT 1 FROM knowledge_active_v1 a
                       WHERE a.corpus=chat_history_v1.corpus AND a.id<>chat_history_v1.version)"""
        args = (corpus, through_sequence)
        if dry_run:
            return db.execute(f"SELECT COUNT(*) FROM chat_history_v1 {where}", args).fetchone()[0]
        return db.execute(f"DELETE FROM chat_history_v1 {where}", args).rowcount
