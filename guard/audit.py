"""SQLite audit trail. Every request and decision is stored; history also feeds ML features."""

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from guard.models import Decision, Outcome, PurchaseRequest

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    request_id TEXT NOT NULL UNIQUE,
    agent_id TEXT NOT NULL,
    cardholder_id TEXT NOT NULL,
    merchant_id TEXT NOT NULL,
    merchant_name TEXT NOT NULL,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    outcome TEXT NOT NULL,
    reasons TEXT NOT NULL,
    risk_score REAL,
    model_version TEXT,
    ml_available INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    explanation TEXT,
    cardholder_response TEXT
);
CREATE INDEX IF NOT EXISTS ix_card_time ON decisions (cardholder_id, created_at);
"""


class AuditStore:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)

    # ---- history used for rules and ML features ----
    def spent_today(self, cardholder_id: str) -> float:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        row = self._one(
            "SELECT COALESCE(SUM(amount), 0) s FROM decisions WHERE cardholder_id=? AND created_at>=? "
            "AND (outcome='APPROVE' OR cardholder_response='CONFIRMED')",
            (cardholder_id, start),
        )
        return float(row["s"])

    def purchases_last_hour(self, cardholder_id: str) -> int:
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        row = self._one("SELECT COUNT(*) n FROM decisions WHERE cardholder_id=? AND created_at>=?", (cardholder_id, since))
        return int(row["n"])

    def is_new_merchant(self, cardholder_id: str, merchant_id: str) -> bool:
        row = self._one(
            "SELECT COUNT(*) n FROM decisions WHERE cardholder_id=? AND merchant_id=? AND outcome='APPROVE'",
            (cardholder_id, merchant_id),
        )
        return row["n"] == 0

    # ---- decisions ----
    def find(self, request_id: str) -> Decision | None:
        row = self._one("SELECT * FROM decisions WHERE request_id=?", (request_id,))
        return _to_decision(row) if row else None

    def save(self, req: PurchaseRequest, d: Decision) -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO decisions (created_at, request_id, agent_id, cardholder_id, merchant_id, merchant_name, "
                "category, amount, outcome, reasons, risk_score, model_version, ml_available, latency_ms) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    datetime.now(timezone.utc).isoformat(), req.request_id, req.agent_id, req.cardholder_id,
                    req.merchant_id, req.merchant_name, req.category, req.amount, d.outcome.value,
                    json.dumps(d.reasons), d.risk_score, d.model_version, int(d.ml_available), d.latency_ms,
                ),
            )
            self.conn.commit()
            return cur.lastrowid

    def set_explanation(self, decision_id: int, text: str) -> None:
        self._write("UPDATE decisions SET explanation=? WHERE id=?", (text, decision_id))

    def set_cardholder_response(self, decision_id: int, confirmed: bool) -> None:
        self._write(
            "UPDATE decisions SET cardholder_response=? WHERE id=? AND outcome='STEP_UP'",
            ("CONFIRMED" if confirmed else "REJECTED", decision_id),
        )

    def get_row(self, decision_id: int) -> dict | None:
        row = self._one("SELECT * FROM decisions WHERE id=?", (decision_id,))
        return _row_dict(row) if row else None

    def recent(self, limit: int = 50, cardholder_id: str | None = None) -> list[dict]:
        if cardholder_id:
            rows = self._all("SELECT * FROM decisions WHERE cardholder_id=? ORDER BY id DESC LIMIT ?", (cardholder_id, limit))
        else:
            rows = self._all("SELECT * FROM decisions ORDER BY id DESC LIMIT ?", (limit,))
        return [_row_dict(r) for r in rows]

    def stats(self) -> dict:
        counts = {r["outcome"]: r["n"] for r in self._all("SELECT outcome, COUNT(*) n FROM decisions GROUP BY outcome")}
        latencies = sorted(r["latency_ms"] for r in self._all("SELECT latency_ms FROM decisions ORDER BY id DESC LIMIT 1000"))
        pct = lambda p: latencies[min(len(latencies) - 1, int(p * len(latencies)))] if latencies else 0.0  # noqa: E731
        ml_down = self._one("SELECT COUNT(*) n FROM decisions WHERE ml_available=0")["n"]
        return {
            "counts": {o.value: counts.get(o.value, 0) for o in Outcome},
            "total": sum(counts.values()),
            "latency_p50_ms": round(pct(0.5), 1),
            "latency_p95_ms": round(pct(0.95), 1),
            "ml_unavailable": ml_down,
        }

    def reset(self) -> None:
        self._write("DELETE FROM decisions", ())

    # ---- helpers ----
    def _one(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchone()

    def _all(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def _write(self, sql, args):
        with self.lock:
            self.conn.execute(sql, args)
            self.conn.commit()


def _row_dict(row) -> dict:
    d = dict(row)
    d["reasons"] = json.loads(d["reasons"])
    d["ml_available"] = bool(d["ml_available"])
    return d


def _to_decision(row) -> Decision:
    d = _row_dict(row)
    return Decision(
        decision_id=d["id"], request_id=d["request_id"], outcome=Outcome(d["outcome"]), reasons=d["reasons"],
        risk_score=d["risk_score"], model_version=d["model_version"], ml_available=d["ml_available"],
        latency_ms=d["latency_ms"], explanation=d["explanation"],
    )
