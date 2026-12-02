"""SQLite storage for intro slots (with provenance) and the referral ledger.

Defaults to an in-memory database so the demo and tests need no setup.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .referrals import Referral

PENDING, CREATED, REJECTED = "pending", "created", "not_a_referral"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS intro_slots (
    contact_url TEXT PRIMARY KEY,
    slots_json  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS referrals (
    client        TEXT NOT NULL,
    referrer_id   TEXT NOT NULL,
    referrer_name TEXT NOT NULL,
    referred_key  TEXT NOT NULL,
    referred_name TEXT,
    referred_email TEXT,
    kind          TEXT,
    evidence      TEXT,
    message_id    TEXT,
    referred_on   TEXT,
    status        TEXT NOT NULL DEFAULT 'pending',
    UNIQUE (client, referrer_id, referred_key)
);
"""


class Store:
    """Slots and referral ledger in one SQLite connection."""

    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path)
        self.db.executescript(_SCHEMA)

    # ── intro slots ────────────────────────────────────────────────────────────────

    def load_slots(self, contact_url: str) -> List[Dict[str, Any]]:
        """The contact's saved slots, positional; [] when none."""
        row = self.db.execute(
            "SELECT slots_json FROM intro_slots WHERE contact_url = ?", (contact_url,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def save_slots(self, contact_url: str, slots: List[Dict[str, Any]]) -> None:
        """Save slots as-is, including interior `{}` holes and each pick's `playbook`."""
        self.db.execute(
            "INSERT INTO intro_slots VALUES (?, ?) "
            "ON CONFLICT(contact_url) DO UPDATE SET slots_json = excluded.slots_json",
            (contact_url, json.dumps(slots)),
        )
        self.db.commit()

    # ── referral ledger ────────────────────────────────────────────────────────────

    def record_referrals(
        self, client: str, referrer_id: str, referrer_name: str, refs: Iterable[Referral]
    ) -> int:
        """Upsert referrals. A row ruled out stays ruled out; a created row stays created."""
        written = 0
        for r in refs:
            prev = self.db.execute(
                "SELECT status FROM referrals WHERE client=? AND referrer_id=? AND referred_key=?",
                (client, referrer_id, r.referred_key),
            ).fetchone()
            if prev and prev[0] == REJECTED:
                continue
            status = prev[0] if prev else PENDING
            self.db.execute(
                "INSERT INTO referrals VALUES (?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(client, referrer_id, referred_key) DO UPDATE SET "
                "evidence=excluded.evidence, status=?",
                (client, referrer_id, referrer_name, r.referred_key, r.name, r.email, r.kind,
                 r.evidence, r.message_id, r.referred_on, status, status),
            )
            written += 1
        self.db.commit()
        return written

    def set_status(self, client: str, referred_key: str, status: str) -> None:
        """Mark every ledger row for one referred person (e.g. created, not_a_referral)."""
        self.db.execute(
            "UPDATE referrals SET status=? WHERE client=? AND referred_key=?",
            (status, client, referred_key),
        )
        self.db.commit()

    def pending(self, client: str) -> List[Tuple[str, str, str, str]]:
        """Referred people still waiting to become contacts: (key, name, email, kind)."""
        return list(self.db.execute(
            "SELECT DISTINCT referred_key, referred_name, referred_email, kind "
            "FROM referrals WHERE client=? AND status=? ORDER BY referred_on",
            (client, PENDING),
        ))

    def referred_by(self, client: str, referred_key: str) -> List[Dict[str, str]]:
        """Who referred this person, oldest first. This is what credits the referee."""
        rows = self.db.execute(
            "SELECT referrer_id, referrer_name, kind, referred_on FROM referrals "
            "WHERE client=? AND referred_key=? AND status!=? ORDER BY referred_on",
            (client, referred_key, REJECTED),
        )
        return [dict(zip(("referrer_id", "referrer_name", "kind", "on"), r)) for r in rows]

    def referral_count(self, client: str, window: Optional[Tuple[str, str]] = None) -> int:
        """Distinct referred PEOPLE. A person referred twice counts once; referrers never count."""
        sql = "SELECT COUNT(DISTINCT referred_key) FROM referrals WHERE client=? AND status!=?"
        args: List[Any] = [client, REJECTED]
        if window:
            sql += " AND referred_on BETWEEN ? AND ?"
            args += list(window)
        return int(self.db.execute(sql, args).fetchone()[0])

    def referrals_section(self, client: str) -> List[Dict[str, Any]]:
        """The people shown in a 'Referrals' section: the referees, each with their credits."""
        keys = [r[0] for r in self.db.execute(
            "SELECT referred_key, MIN(referred_on) FROM referrals WHERE client=? AND status!=? "
            "GROUP BY referred_key ORDER BY MIN(referred_on)", (client, REJECTED))]
        out = []
        for k in keys:
            name = self.db.execute(
                "SELECT referred_name FROM referrals WHERE client=? AND referred_key=? LIMIT 1",
                (client, k)).fetchone()[0]
            out.append({"key": k, "name": name, "referred_by": self.referred_by(client, k)})
        return out
