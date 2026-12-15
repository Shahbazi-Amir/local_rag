"""Version-bound chat history and shared local generation adapter."""

from contextlib import closing
from dataclasses import asdict
import json
import sqlite3

from generation import GenerationResult, adapt_pilot
from generation_context import select_local_context
from knowledge_versions import search_active


def local_backend(llm, model):
    generator = adapt_pilot(llm, model)

    def generate(question, hits):
        context = select_local_context(llm, question, (chunk for chunk, _ in hits))
        if context.request is None:
            return GenerationResult("local", model, "no_evidence", (), "extractive")
        return generator.generate(context.request)

    return generate


def chat_turn(db_path, corpus, question, generate):
    version, hits = search_active(db_path, corpus, question)
    result = generate(question, hits)
    receipt = {"version_id": version, "question": question, "result": asdict(result)}
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM knowledge_active_v1 WHERE corpus=?", (corpus,)).fetchone()
        if row != (version,):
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
