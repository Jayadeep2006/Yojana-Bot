import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings


def utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: str) -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._init_schema()

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    channel TEXT NOT NULL,
                    language TEXT DEFAULT 'en',
                    stage TEXT DEFAULT 'intake',
                    pending_field TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversation_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                );

                CREATE TABLE IF NOT EXISTS user_profiles (
                    session_id TEXT PRIMARY KEY,
                    profile_json TEXT NOT NULL,
                    confidence REAL DEFAULT 0.0,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                );

                CREATE TABLE IF NOT EXISTS matched_schemes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    scheme_name TEXT NOT NULL,
                    eligibility_reason TEXT NOT NULL,
                    benefit_summary TEXT NOT NULL,
                    checklist_json TEXT NOT NULL,
                    score REAL DEFAULT 0.0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                );
                """
            )

            # Backward-compatible migration for existing local DB files.
            try:
                conn.execute("ALTER TABLE sessions ADD COLUMN pending_field TEXT DEFAULT ''")
            except sqlite3.OperationalError:
                pass

    def get_or_create_session(self, session_id: str, channel: str) -> dict:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if row:
                return dict(row)

            now = utc_now()
            conn.execute(
                """
                INSERT INTO sessions(session_id, channel, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, channel, now, now),
            )
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            return dict(row)

    def update_session_stage(self, session_id: str, stage: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE sessions SET stage = ?, updated_at = ? WHERE session_id = ?",
                (stage, utc_now(), session_id),
            )

    def update_session_language(self, session_id: str, language: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE sessions SET language = ?, updated_at = ? WHERE session_id = ?",
                (language, utc_now(), session_id),
            )

    def update_pending_field(self, session_id: str, pending_field: str) -> None:
        with self.connection() as conn:
            conn.execute(
                "UPDATE sessions SET pending_field = ?, updated_at = ? WHERE session_id = ?",
                (pending_field, utc_now(), session_id),
            )

    def add_message(self, session_id: str, role: str, message: str) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO conversation_history(session_id, role, message, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, message, utc_now()),
            )

    def get_conversation(self, session_id: str) -> list[dict]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT role, message, created_at
                FROM conversation_history
                WHERE session_id = ?
                ORDER BY id ASC
                """,
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_profile(self, session_id: str, profile: dict, confidence: float = 0.0) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO user_profiles(session_id, profile_json, confidence, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    profile_json = excluded.profile_json,
                    confidence = excluded.confidence,
                    updated_at = excluded.updated_at
                """,
                (session_id, json.dumps(profile, ensure_ascii=True), confidence, utc_now()),
            )

    def get_profile(self, session_id: str) -> dict:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT profile_json FROM user_profiles WHERE session_id = ?", (session_id,)
            ).fetchone()
            if not row:
                return {}
            return json.loads(row["profile_json"])

    def replace_matches(self, session_id: str, matches: list[dict]) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM matched_schemes WHERE session_id = ?", (session_id,))
            for item in matches:
                conn.execute(
                    """
                    INSERT INTO matched_schemes(
                        session_id, scheme_name, eligibility_reason, benefit_summary,
                        checklist_json, score, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        item["scheme_name"],
                        item["eligibility_reason"],
                        item["benefit_summary"],
                        json.dumps(item["checklist"], ensure_ascii=True),
                        float(item.get("score", 0.0)),
                        utc_now(),
                    ),
                )

    def get_matches(self, session_id: str) -> list[dict]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT scheme_name, eligibility_reason, benefit_summary, checklist_json, score
                FROM matched_schemes
                WHERE session_id = ?
                ORDER BY score DESC, id ASC
                """,
                (session_id,),
            ).fetchall()
            results = []
            for row in rows:
                item = dict(row)
                item["checklist"] = json.loads(item.pop("checklist_json"))
                results.append(item)
            return results


settings = get_settings()
db = Database(settings.database_path)
