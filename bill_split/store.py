"""One SQLite file: receipts split per caller (for billing) and the open bill of each chat (for follow-up answers)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time

OPEN_BILL_SECONDS = 6 * 3600


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.lock = threading.Lock()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS calls (caller TEXT, kind TEXT, at REAL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS bills (caller TEXT, session TEXT, reading TEXT, messages TEXT, at REAL,"
                        " PRIMARY KEY (caller, session))")

    def log_call(self, caller: str, kind: str):
        with self.lock:
            self.db.execute("INSERT INTO calls VALUES (?,?,?)", (caller, kind, time.time()))

    def open_bill(self, caller: str, session: str, reading: dict, message: str):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO bills VALUES (?,?,?,?,?)",
                            (caller, session, json.dumps(reading), json.dumps([message]), time.time()))

    def bill(self, caller: str, session: str):
        """(reading, earlier messages) of this chat's open bill, or None. Only the same caller and chat see it."""
        row = self.db.execute("SELECT reading, messages, at FROM bills WHERE caller=? AND session=?", (caller, session)).fetchone()
        if not row or time.time() - row[2] > OPEN_BILL_SECONDS:
            return None
        return json.loads(row[0]), json.loads(row[1])

    def add_message(self, caller: str, session: str, message: str):
        with self.lock:
            got = self.bill(caller, session)
            if got:
                self.db.execute("UPDATE bills SET messages=?, at=? WHERE caller=? AND session=?",
                                (json.dumps(got[1] + [message]), time.time(), caller, session))

    def close_bill(self, caller: str, session: str):
        with self.lock:
            self.db.execute("DELETE FROM bills WHERE caller=? AND session=?", (caller, session))
