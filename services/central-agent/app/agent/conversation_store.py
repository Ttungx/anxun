from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ConversationStore:
    """SQLite-backed conversation persistence, replacing the in-memory `_chat_history`.

    Each conversation is an append-only log of (role, content) turns keyed by
    `conversation_id`. `load` returns the most recent `limit` turns in
    chronological (oldest-first) order, ready to prepend to an LLM message list.
    """

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        conversation_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_conv_id ON conversations(conversation_id, id)"
                )
                conn.commit()
            finally:
                conn.close()

    def append(self, conversation_id: str, *, role: str, content: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "INSERT INTO conversations (conversation_id, role, content, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (conversation_id, role, content, _now_iso()),
                )
                conn.commit()
            finally:
                conn.close()

    def load(self, conversation_id: str, *, limit: int = 20) -> list[dict[str, str]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT role, content FROM conversations "
                "WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        finally:
            conn.close()
        # fetch newest-first (DESC) then reverse to chronological order.
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
