"""Long-term memory: one summary per run, compared with the previous one."""
import json
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path


class History:
    def __init__(self, path: Path):
        self.path = path

    def _execute(self, sql, params):
        # A damaged file raises sqlite3.Error. It is never recreated, so nothing is lost.
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("CREATE TABLE IF NOT EXISTS runs "
                               "(id INTEGER PRIMARY KEY, client_id TEXT NOT NULL, run TEXT NOT NULL)")
            return connection.execute(sql, params).fetchone()

    def latest(self, client_id):
        row = self._execute("SELECT run FROM runs WHERE client_id = ? ORDER BY id DESC LIMIT 1", (client_id,))
        return json.loads(row[0]) if row else None

    def save(self, client_id, run):
        self._execute("INSERT INTO runs (client_id, run) VALUES (?, ?)", (client_id, json.dumps(run)))


def compare(previous, current):
    """What changed. With data missing, nothing is claimed resolved and no value change is given."""
    now = current["finding_keys"]
    before = previous["finding_keys"] if previous else []
    comparable = bool(previous) and not previous["partial"] and not current["partial"] \
        and previous["base_currency"] == current["base_currency"]
    return {
        "previous_run_at": previous["run_at"] if previous else None,
        "new": [k for k in now if k not in before],
        "recurring": [k for k in now if k in before],
        "resolved": [] if current["partial"] else [k for k in before if k not in now],
        "value_change": str(Decimal(current["portfolio_value"]) - Decimal(previous["portfolio_value"]))
        if comparable else None,
    }
