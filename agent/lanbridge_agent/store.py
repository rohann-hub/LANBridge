import json
import sqlite3
import time
from pathlib import Path

MAX_BYTES = 100_000_000


class Store:
    """Keep identity, last good configuration and unsent samples together."""

    def __init__(self, path: Path):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS queue(id INTEGER PRIMARY KEY, created REAL NOT NULL, body BLOB NOT NULL);
        """)

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO state VALUES (?,?)", (key, json.dumps(value))
            )

    def add(self, batch):
        raw = json.dumps(batch, allow_nan=False, separators=(",", ":")).encode()
        now = time.time()
        with self.db:
            self.db.execute("INSERT INTO queue(created,body) VALUES (?,?)", (now, raw))
            dropped = self.db.execute(
                "DELETE FROM queue WHERE created < ?", (now - 86400,)
            ).rowcount
            size = self.db.execute("SELECT sum(length(body)) FROM queue").fetchone()[0]
            while size > MAX_BYTES:
                size -= self.db.execute(
                    "DELETE FROM queue WHERE id=(SELECT min(id) FROM queue) RETURNING length(body)"
                ).fetchone()[0]
                dropped += 1
            if dropped:
                self.set("dropped", self.get("dropped", 0) + dropped)

    def pending(self):
        return self.db.execute("SELECT count(*) FROM queue").fetchone()[0]

    def next_batches(self):
        # Send the newest first, then drain up to five old batches per cycle.
        newest = self.db.execute(
            "SELECT id,body FROM queue ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if newest:
            yield newest
            yield from self.db.execute(
                "SELECT id,body FROM queue WHERE id<? ORDER BY id LIMIT 5", (newest[0],)
            ).fetchall()

    def remove(self, row_id, rejected):
        with self.db:
            self.db.execute("DELETE FROM queue WHERE id=?", (row_id,))
            if rejected:
                self.set("dropped", self.get("dropped", 0) + 1)
