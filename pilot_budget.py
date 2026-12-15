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
    contingency_percent: int = 0

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 for n in (
            self.input_limit, self.output_limit, self.input_per_million_rial,
            self.output_per_million_rial, self.approved_total_rial,
        )):
            raise ValueError("budget limits and rates must be positive integers")
        if type(self.reasoning_limit) is not int or self.reasoning_limit < 0:
            raise ValueError("invalid reasoning limit")
        if type(self.contingency_percent) is not int or not 0 <= self.contingency_percent <= 100:
            raise ValueError("invalid cost contingency")
        if self.reasoning_per_million_rial is not None and (
            type(self.reasoning_per_million_rial) is not int or self.reasoning_per_million_rial < 0
        ):
            raise ValueError("invalid separate reasoning rate")

    @property
    def reservation(self):
        # Integer millionths of a rial avoid rounding at every checkpoint.
        gross = (self.input_limit * self.input_per_million_rial
                 + self.output_limit * self.output_per_million_rial
                 + self.reasoning_limit * (self.reasoning_per_million_rial or 0))
        return self.with_contingency(gross)

    def with_contingency(self, amount):
        return (amount * (100 + self.contingency_percent) + 99) // 100

    def rated_usage(self, usage: Usage | None):
        if usage is None or usage.reasoning_tokens is None:
            raise GenerationError("billing unknown: usage or reasoning count missing")
        if any(type(n) is not int or not 0 <= n <= limit for n, limit in (
            (usage.input_tokens, self.input_limit),
            (usage.output_tokens, self.output_limit),
            (usage.reasoning_tokens, self.reasoning_limit),
        )):
            raise GenerationError("reported usage exceeds the approved envelope")
        included = usage.reasoning_in_completion is True or self.reasoning_per_million_rial is None
        if included and usage.reasoning_tokens > usage.output_tokens:
            raise GenerationError("reasoning exceeds completion tokens under inclusive billing")
        return (usage.input_tokens * self.input_per_million_rial
                + usage.output_tokens * self.output_per_million_rial
                + usage.reasoning_tokens * (0 if included else self.reasoning_per_million_rial))


def run_once(path: Path, key: str, budget: Budget, dispatch, prerequisite: str | None = None):
    """Reserve before dispatch; count unresolved reservations toward cumulative budget."""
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
            if row is not None:
                if row[0] == "complete":
                    return json.loads(row[1])
                raise GenerationError("existing failed, pending or unknown dispatch cannot be retried")
            if db.execute("SELECT 1 FROM attempts WHERE state IN ('pending', 'overrun')").fetchone():
                raise GenerationError("pending or overrun dispatch requires reconciliation")
            if prerequisite is not None and not db.execute(
                "SELECT 1 FROM attempts WHERE key = ? AND state = 'complete'", (prerequisite,)
            ).fetchone():
                raise GenerationError("reviewed canary checkpoint is missing")
            used, = db.execute("""SELECT COALESCE(SUM(
                CASE WHEN state = 'unknown' THEN reserved ELSE COALESCE(rated, 0) END
                ), 0) FROM attempts""").fetchone()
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
                "status": result.status,
                "claims": [asdict(claim) for claim in result.claims],
            }
            rated = budget.rated_usage(result.usage)
            receipt = asdict(result)
            receipt.update(latency_seconds=latency,
                           rated_cost_rial=str(Decimal(rated) / 1_000_000),
                           provider_charge_rial=None,
                           provisional_budget_debit_rial=str(
                               Decimal(budget.with_contingency(rated)) / 1_000_000),
                           tariff=asdict(budget))
            encoded = json.dumps(receipt, ensure_ascii=False)
        except Exception as exc:
            diagnostics = getattr(exc, "arvan_diagnostics", None)
            observed = observed or {}
            if diagnostics is not None:
                observed["envelope"] = diagnostics
            observed["latency_seconds"] = monotonic() - start
            usage = observed.get("usage") or {}
            counts = (observed.get("envelope") or {}).get("usage_counts") or {}
            values = ((usage.get("input_tokens"), budget.input_limit),
                      (usage.get("output_tokens"), budget.output_limit),
                      (usage.get("reasoning_tokens"), budget.reasoning_limit),
                      (counts.get("prompt_tokens"), budget.input_limit),
                      (counts.get("completion_tokens"), budget.output_limit),
                      (counts.get("reasoning_tokens"), budget.reasoning_limit),
                      (counts.get("nested_reasoning_tokens"), budget.reasoning_limit))
            state = "overrun" if any(type(n) is int and n > cap for n, cap in values) else "unknown"
            debit = None
            validated_usage = getattr(exc, "arvan_billable_usage", None)
            if state == "unknown" and validated_usage is not None:
                observed["validated_usage"] = asdict(validated_usage)
                try:
                    rated = budget.rated_usage(validated_usage)
                except GenerationError:
                    pass
                else:
                    debit = budget.with_contingency(rated)
                    observed["rated_cost_rial"] = str(Decimal(rated) / 1_000_000)
                    state = "rejected_rated"
            with db:
                db.execute("UPDATE attempts SET state = ?, rated = ?, receipt = ? WHERE key = ?",
                           (state, debit, json.dumps(observed), key))
            raise
        with db:
            db.execute("UPDATE attempts SET state = 'complete', rated = ?, receipt = ? WHERE key = ?",
                       (budget.with_contingency(rated), encoded, key))
        return json.loads(encoded)


def reconcile_unknown(path: Path, key: str, actual_charge_rial: Decimal, receipt_reference: str):
    """Settle an unknown charge from verified billing evidence without replaying it."""
    if not receipt_reference.strip() or not actual_charge_rial.is_finite() or actual_charge_rial < 0:
        raise ValueError("valid billing evidence and nonnegative charge are required")
    micro_rial = actual_charge_rial * 1_000_000
    if micro_rial != micro_rial.to_integral_value() or micro_rial > 2**63 - 1:
        raise ValueError("unsupported precision or charge size")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT state, receipt FROM attempts WHERE key = ?", (key,)).fetchone()
        if row is None or row[0] not in ("unknown", "overrun"):
            raise GenerationError("only an unknown dispatch can be reconciled")
        receipt = {
            "prior_observation": json.loads(row[1] or "null"),
            "provider_charge_rial": str(actual_charge_rial),
            "billing_receipt_reference": receipt_reference,
        }
        db.execute("UPDATE attempts SET state = 'reconciled', rated = ?, receipt = ? WHERE key = ?",
                   (int(micro_rial), json.dumps(receipt), key))


def checkpoint_totals(path: Path):
    """Report aggregate ledger state without exposing payloads or credentials."""
    if not path.exists():
        return {"attempts": {}, "unresolved_reserve_rial": "0",
                "accounted_budget_debit_rial": "0", "verified_panel_rial": None}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""
            SELECT state, COUNT(*), SUM(reserved), COALESCE(SUM(rated), 0)
            FROM attempts GROUP BY state
        """).fetchall()
    return {
        "attempts": {state: count for state, count, _, _ in rows},
        "unresolved_reserve_rial": str(Decimal(sum(
            reserved for state, _, reserved, _ in rows if state in ("unknown", "pending", "overrun")
        )) / 1_000_000),
        "accounted_budget_debit_rial": str(Decimal(sum(rated for _, _, _, rated in rows)) / 1_000_000),
        "verified_panel_rial": (
            str(Decimal(sum(rated for state, _, _, rated in rows if state == "reconciled"))
                / 1_000_000)
            if any(state == "reconciled" for state, _, _, _ in rows) else None
        ),
    }
