"""Transactional dispatch checkpoints and financial limits for an approved pilot."""

from contextlib import closing
from dataclasses import asdict, dataclass
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from time import monotonic

from generation import GenerationError, Usage


@dataclass(frozen=True)
class Budget:
    input_limit: int
    output_limit: int
    reasoning_limit: int
    input_per_million_rial: int
    output_per_million_rial: int
    reasoning_per_million_rial: int | None
    approved_total_rial: int

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 for n in (
            self.input_limit, self.output_limit, self.input_per_million_rial,
            self.output_per_million_rial, self.approved_total_rial,
        )):
            raise ValueError("budget limits and rates must be positive integers")
        if type(self.reasoning_limit) is not int or self.reasoning_limit < 0:
            raise ValueError("invalid reasoning limit")
        if self.reasoning_per_million_rial is not None and (
            type(self.reasoning_per_million_rial) is not int or self.reasoning_per_million_rial < 0
        ):
            raise ValueError("invalid separate reasoning rate")

    @property
    def reservation(self):
        # Integer millionths of a rial avoid rounding at every checkpoint.
        return (self.input_limit * self.input_per_million_rial
                + self.output_limit * self.output_per_million_rial
                + self.reasoning_limit * (self.reasoning_per_million_rial or 0))

    def rated_usage(self, usage: Usage | None):
        if usage is None or usage.reasoning_tokens is None:
            raise GenerationError("billing unknown: usage or reasoning count missing")
        if any(type(n) is not int or not 0 <= n <= limit for n, limit in (
            (usage.input_tokens, self.input_limit),
            (usage.output_tokens, self.output_limit),
            (usage.reasoning_tokens, self.reasoning_limit),
        )):
            raise GenerationError("reported usage exceeds the approved envelope")
        if self.reasoning_per_million_rial is None and usage.reasoning_tokens > usage.output_tokens:
            raise GenerationError("reasoning exceeds completion tokens under inclusive billing")
        return (usage.input_tokens * self.input_per_million_rial
                + usage.output_tokens * self.output_per_million_rial
                + usage.reasoning_tokens * (self.reasoning_per_million_rial or 0))


def run_once(path: Path, key: str, budget: Budget, dispatch, prerequisite: str | None = None):
    """Store pending before dispatch; block on pending or unknown across processes."""
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS attempts (
                    key TEXT PRIMARY KEY, state TEXT NOT NULL, reserved INTEGER NOT NULL,
                    rated INTEGER, receipt TEXT
                )
            """)
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state, receipt FROM attempts WHERE key = ?", (key,)).fetchone()
            if row is not None and row[0] == "complete":
                return json.loads(row[1])
            if db.execute("SELECT 1 FROM attempts WHERE state != 'complete'").fetchone():
                raise GenerationError("pending or unknown dispatch requires reconciliation")
            if prerequisite is not None and not db.execute(
                "SELECT 1 FROM attempts WHERE key = ? AND state = 'complete'", (prerequisite,)
            ).fetchone():
                raise GenerationError("reviewed canary checkpoint is missing")
            used, = db.execute("SELECT COALESCE(SUM(rated), 0) FROM attempts").fetchone()
            if used + budget.reservation > budget.approved_total_rial * 1_000_000:
                raise GenerationError("next reservation exceeds the approved budget")
            db.execute("INSERT INTO attempts VALUES (?, 'pending', ?, NULL, NULL)",
                       (key, budget.reservation))

        observed = None
        start = monotonic()
        try:
            result = dispatch()
            latency = monotonic() - start
            observed = {
                "provider_response_id": result.provider_response_id,
                "usage": asdict(result.usage) if result.usage else None,
                "latency_seconds": latency,
            }
            rated = budget.rated_usage(result.usage)
            receipt = asdict(result)
            receipt.update(latency_seconds=latency,
                           rated_cost_rial=str(Decimal(rated) / 1_000_000),
                           provider_charge_rial=None)
            encoded = json.dumps(receipt, ensure_ascii=False)
        except Exception:
            with db:
                db.execute("UPDATE attempts SET state = 'unknown', receipt = ? WHERE key = ?",
                           (json.dumps(observed), key))
            raise
        with db:
            db.execute("UPDATE attempts SET state = 'complete', rated = ?, receipt = ? WHERE key = ?",
                       (rated, encoded, key))
        return json.loads(encoded)
