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

-- Rule overrides edited by the cardholder in the app; merged over the YAML policy.
CREATE TABLE IF NOT EXISTS cardholder_rules (
    cardholder_id TEXT PRIMARY KEY,
    rules TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
-- Paused agents. scope = a cardholder id (cardholder kill switch) or '*' (paused by the risk team).
CREATE TABLE IF NOT EXISTS agent_pauses (
    agent_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (agent_id, scope)
);
CREATE TABLE IF NOT EXISTS merchant_blocklist (
    merchant_id TEXT PRIMARY KEY,
    merchant_name TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# Columns added after the first release; added in place on older databases.
MIGRATIONS = {
    "reviewed_at": "ALTER TABLE decisions ADD COLUMN reviewed_at TEXT",
    "review_note": "ALTER TABLE decisions ADD COLUMN review_note TEXT",
}


class AuditStore:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            existing = {r["name"] for r in self.conn.execute("PRAGMA table_info(decisions)")}
            for column, sql in MIGRATIONS.items():
                if column not in existing:
                    self.conn.execute(sql)
            self.conn.commit()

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

    def recent(
        self,
        limit: int = 50,
        cardholder_id: str | None = None,
        outcome: str | None = None,
        category: str | None = None,
        agent_id: str | None = None,
        q: str | None = None,
        since_id: int | None = None,
        before_id: int | None = None,
    ) -> list[dict]:
        where, args = [], []
        filters = (("cardholder_id", cardholder_id), ("outcome", outcome), ("category", category), ("agent_id", agent_id))
        for column, value in filters:
            if value:
                where.append(f"{column}=?")
                args.append(value)
        if q:
            where.append("(merchant_name LIKE ? OR reasons LIKE ? OR request_id LIKE ?)")
            args += [f"%{q}%"] * 3
        if since_id is not None:
            where.append("id>?")
            args.append(since_id)
        if before_id is not None:
            where.append("id<?")
            args.append(before_id)
        sql = "SELECT * FROM decisions" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ?"
        return [_row_dict(r) for r in self._all(sql, (*args, limit))]

    def timeseries(self, minutes: int = 60, bucket_minutes: int = 5) -> list[dict]:
        """Decision counts per time bucket and outcome, oldest first."""
        since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        rows = self._all("SELECT created_at, outcome FROM decisions WHERE created_at>=?", (since.isoformat(),))
        n = max(1, minutes // bucket_minutes)
        buckets = [
            {"start": (since + timedelta(minutes=i * bucket_minutes)).isoformat(), **{o.value: 0 for o in Outcome}}
            for i in range(n)
        ]
        for r in rows:
            i = int((datetime.fromisoformat(r["created_at"]) - since).total_seconds() // (bucket_minutes * 60))
            buckets[min(max(i, 0), n - 1)][r["outcome"]] += 1
        return buckets

    def agent_stats(self) -> list[dict]:
        rows = self._all(
            "SELECT agent_id, COUNT(*) total, "
            "SUM(outcome='APPROVE') approve, SUM(outcome='STEP_UP') step_up, SUM(outcome='DECLINE') decline, "
            "SUM(reasons LIKE '%signature is invalid%') bad_signature, MAX(created_at) last_seen "
            "FROM decisions GROUP BY agent_id"
        )
        return [dict(r) for r in rows]

    def mark_reviewed(self, decision_id: int, note: str) -> None:
        self._write(
            "UPDATE decisions SET reviewed_at=?, review_note=? WHERE id=?",
            (datetime.now(timezone.utc).isoformat(), note, decision_id),
        )

    # ---- rule overrides, pauses, blocklist ----
    def get_rule_override(self, cardholder_id: str) -> dict | None:
        row = self._one("SELECT rules FROM cardholder_rules WHERE cardholder_id=?", (cardholder_id,))
        return json.loads(row["rules"]) if row else None

    def set_rule_override(self, cardholder_id: str, rules: dict) -> None:
        self._write(
            "INSERT INTO cardholder_rules (cardholder_id, rules, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(cardholder_id) DO UPDATE SET rules=excluded.rules, updated_at=excluded.updated_at",
            (cardholder_id, json.dumps(rules), datetime.now(timezone.utc).isoformat()),
        )

    def pause_agent(self, agent_id: str, scope: str, reason: str) -> None:
        self._write(
            "INSERT OR REPLACE INTO agent_pauses (agent_id, scope, reason, created_at) VALUES (?,?,?,?)",
            (agent_id, scope, reason, datetime.now(timezone.utc).isoformat()),
        )

    def resume_agent(self, agent_id: str, scope: str) -> None:
        self._write("DELETE FROM agent_pauses WHERE agent_id=? AND scope=?", (agent_id, scope))

    def agent_pause(self, agent_id: str, cardholder_id: str) -> dict | None:
        """The pause that applies to this agent for this cardholder, if any (a risk-team pause wins)."""
        row = self._one(
            "SELECT * FROM agent_pauses WHERE agent_id=? AND scope IN ('*', ?) ORDER BY scope='*' DESC LIMIT 1",
            (agent_id, cardholder_id),
        )
        return dict(row) if row else None

    def pauses(self) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM agent_pauses ORDER BY created_at DESC")]

    def block_merchant(self, merchant_id: str, merchant_name: str, reason: str) -> None:
        self._write(
            "INSERT OR REPLACE INTO merchant_blocklist (merchant_id, merchant_name, reason, created_at) VALUES (?,?,?,?)",
            (merchant_id, merchant_name, reason, datetime.now(timezone.utc).isoformat()),
        )

    def unblock_merchant(self, merchant_id: str) -> None:
        self._write("DELETE FROM merchant_blocklist WHERE merchant_id=?", (merchant_id,))

    def merchant_block(self, merchant_id: str) -> dict | None:
        row = self._one("SELECT * FROM merchant_blocklist WHERE merchant_id=?", (merchant_id,))
        return dict(row) if row else None

    def blocked_merchants(self) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM merchant_blocklist ORDER BY created_at DESC")]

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
        with self.lock:
            for table in ("decisions", "cardholder_rules", "agent_pauses", "merchant_blocklist"):
                self.conn.execute(f"DELETE FROM {table}")
            self.conn.commit()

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
