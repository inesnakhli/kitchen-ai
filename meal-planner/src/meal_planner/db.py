"""SQLite storage for the pantry and the shopping list."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .ingredients import normalize

SCHEMA = """
CREATE TABLE IF NOT EXISTS pantry (
    key        TEXT PRIMARY KEY,   -- normalized name, avoids 'Tomato' / 'tomatoes' duplicates
    name       TEXT NOT NULL,
    quantity   REAL NOT NULL DEFAULT 1,
    unit       TEXT NOT NULL DEFAULT '',
    expires_on TEXT                -- ISO date, NULL = does not expire
);
CREATE TABLE IF NOT EXISTS shopping_list (
    key      TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    quantity TEXT NOT NULL DEFAULT '',
    aisle    TEXT NOT NULL DEFAULT 'other',
    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class PantryDB:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # --- pantry -----------------------------------------------------------
    def list_pantry(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT name, quantity, unit, expires_on FROM pantry "
                "ORDER BY expires_on IS NULL, expires_on, name"
            ).fetchall()
        return [dict(r) for r in rows]

    def upsert_item(self, name: str, quantity: float = 1, unit: str = "", expires_on: str | None = None) -> dict:
        item = {"name": name.strip(), "quantity": quantity, "unit": unit, "expires_on": expires_on}
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO pantry (key, name, quantity, unit, expires_on) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET name=excluded.name, quantity=excluded.quantity, "
                "unit=excluded.unit, expires_on=excluded.expires_on",
                (normalize(name), item["name"], quantity, unit, expires_on),
            )
        return item

    def remove_item(self, name: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM pantry WHERE key = ?", (normalize(name),))
        return cur.rowcount > 0

    def replace_pantry(self, items: list[dict]) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM pantry")
        for it in items:
            self.upsert_item(it["name"], it.get("quantity", 1), it.get("unit", ""), it.get("expires_on"))

    # --- shopping list ----------------------------------------------------
    def list_shopping(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT name, quantity, aisle FROM shopping_list ORDER BY aisle, name").fetchall()
        return [dict(r) for r in rows]

    def add_shopping(self, items: list[dict]) -> int:
        with self._conn() as conn:
            for it in items:
                conn.execute(
                    "INSERT INTO shopping_list (key, name, quantity, aisle) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET quantity=excluded.quantity, aisle=excluded.aisle",
                    (normalize(it["name"]), it["name"].strip(), it.get("quantity", ""), it.get("aisle", "other")),
                )
        return len(items)

    def clear_shopping(self) -> int:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM shopping_list")
        return cur.rowcount
