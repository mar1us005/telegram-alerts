"""Remembers which alerts were sent, so each problem is reported once (or again after `repeat_hours`)."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .rules import Alert


class State:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS sent (rule TEXT, key TEXT, sent_at TEXT, PRIMARY KEY (rule, key))")

    def new(self, alerts: list[Alert], repeat_hours: dict[str, int], now: datetime) -> list[Alert]:
        fresh = []
        for alert in alerts:
            row = self.db.execute("SELECT sent_at FROM sent WHERE rule=? AND key=?", (alert.rule, alert.key)).fetchone()
            hours = repeat_hours.get(alert.rule, 0)
            if row is None or (hours and datetime.fromisoformat(row[0]) + timedelta(hours=hours) <= now):
                fresh.append(alert)
        return fresh

    def mark_sent(self, alerts: list[Alert], now: datetime) -> None:
        self.db.executemany("INSERT OR REPLACE INTO sent VALUES (?, ?, ?)", [(a.rule, a.key, now.isoformat()) for a in alerts])
        self.db.commit()

    def clear_resolved(self, rule: str, active_keys: set[str]) -> int:
        """Forget alerts whose problem is gone, so they are reported again if it comes back."""
        keys = [row[0] for row in self.db.execute("SELECT key FROM sent WHERE rule=?", (rule,))]
        resolved = [key for key in keys if key not in active_keys]
        self.db.executemany("DELETE FROM sent WHERE rule=? AND key=?", [(rule, key) for key in resolved])
        self.db.commit()
        return len(resolved)
