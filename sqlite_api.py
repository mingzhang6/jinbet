#!/usr/bin/env python3
"""Serve jinbet locally and persist bet records in SQLite."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("JINBET_DB_PATH", ROOT / "data" / "jinbet.sqlite3"))
HOST = os.environ.get("JINBET_HOST", "127.0.0.1")
PORT = int(os.environ.get("JINBET_PORT", "8765"))
MAX_BODY_BYTES = 32 * 1024 * 1024


def connect_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS bets (
            id TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    return connection


class JinbetHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def _send_json(self, status: int, value: dict) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] != "/api/bets":
            return super().do_GET()
        try:
            with closing(connect_db()) as db:
                rows = db.execute("SELECT payload FROM bets ORDER BY rowid").fetchall()
            self._send_json(200, {"bets": [json.loads(row[0]) for row in rows]})
        except (sqlite3.Error, json.JSONDecodeError) as error:
            self._send_json(500, {"error": str(error)})

    def do_PUT(self) -> None:
        if self.path.split("?", 1)[0] != "/api/bets":
            self._send_json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY_BYTES:
                self._send_json(413, {"error": "Invalid request size"})
                return
            payload = json.loads(self.rfile.read(length))
            bets = payload.get("bets") if isinstance(payload, dict) else None
            if not isinstance(bets, list):
                self._send_json(400, {"error": "Expected {bets: []}"})
                return
            records = []
            seen = set()
            for bet in bets:
                if not isinstance(bet, dict) or not isinstance(bet.get("id"), (str, int)):
                    self._send_json(400, {"error": "Every bet must have an id"})
                    return
                bet_id = str(bet["id"])
                if bet_id in seen:
                    self._send_json(400, {"error": "Duplicate bet id"})
                    return
                seen.add(bet_id)
                records.append((bet_id, json.dumps(bet, ensure_ascii=False, separators=(",", ":"))))
            with closing(connect_db()) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("DELETE FROM bets")
                    db.executemany("INSERT INTO bets (id, payload) VALUES (?, ?)", records)
            self._send_json(200, {"saved": len(records)})
        except (ValueError, json.JSONDecodeError) as error:
            self._send_json(400, {"error": str(error)})
        except sqlite3.Error as error:
            self._send_json(500, {"error": str(error)})

    def log_message(self, format: str, *args) -> None:
        print("[%s] %s" % (self.log_date_time_string(), format % args))


if __name__ == "__main__":
    with closing(connect_db()):
        pass
    print(f"Jinbet local server: http://{HOST}:{PORT}/")
    print(f"SQLite database: {DB_PATH}")
    ThreadingHTTPServer((HOST, PORT), JinbetHandler).serve_forever()
