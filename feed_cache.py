"""Bounded, restart-safe OHLC cache. Credentials are represented by hashes only."""
import json
import sqlite3
import time
from contextlib import contextmanager


class FeedCache:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=5)
        try:
            con.execute('CREATE TABLE IF NOT EXISTS history(cache_key TEXT PRIMARY KEY,payload TEXT NOT NULL,updated_at REAL NOT NULL)')
            yield con
            con.commit()
        finally:
            con.close()

    def get(self, key):
        try:
            with self.connection() as con:
                row = con.execute('SELECT payload FROM history WHERE cache_key=?',(key,)).fetchone()
            return json.loads(row[0]) if row else {}
        except (OSError,sqlite3.Error,ValueError):
            return {}

    def put(self, key, value):
        try:
            with self.connection() as con:
                con.execute('INSERT INTO history VALUES(?,?,?) ON CONFLICT(cache_key) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at',
                            (key,json.dumps(value,allow_nan=False),time.time()))
                con.execute('DELETE FROM history WHERE cache_key NOT IN (SELECT cache_key FROM history ORDER BY updated_at DESC LIMIT 200)')
        except (OSError,sqlite3.Error,ValueError):
            pass  # A cache failure cannot convert old prices into fresh data.
