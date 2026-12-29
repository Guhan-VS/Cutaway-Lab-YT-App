"""SQLite persistence layer for topics, generated videos, events, and settings."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from backend.config import DB_PATH, ensure_directories

_lock = threading.RLock()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection() -> sqlite3.Connection:
    ensure_directories()
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS topics (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                notes TEXT DEFAULT '',
                category TEXT DEFAULT 'General',
                template TEXT DEFAULT 'explainer',
                format TEXT DEFAULT '9x16',
                theme TEXT DEFAULT 'slate_amber',
                voice TEXT DEFAULT 'en-US-AndrewNeural',
                target_seconds INTEGER DEFAULT 45,
                privacy TEXT DEFAULT 'unlisted',
                status TEXT DEFAULT 'queued',
                priority INTEGER DEFAULT 0,
                error_message TEXT DEFAULT '',
                retry_count INTEGER DEFAULT 0,
                video_id TEXT DEFAULT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS videos (
                id TEXT PRIMARY KEY,
                topic_id TEXT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                tags_json TEXT DEFAULT '[]',
                format TEXT DEFAULT '16x9',
                theme TEXT DEFAULT 'slate_amber',
                voice TEXT DEFAULT 'en-US-AndrewNeural',
                privacy TEXT DEFAULT 'unlisted',
                status TEXT DEFAULT 'pending_review',
                progress INTEGER DEFAULT 0,
                stage_label TEXT DEFAULT '',
                duration_seconds REAL DEFAULT 0.0,
                file_path TEXT DEFAULT '',
                thumbnail_path TEXT DEFAULT '',
                storyboard_json TEXT DEFAULT '{}',
                captions_vtt TEXT DEFAULT '',
                review_note TEXT DEFAULT '',
                script_source TEXT DEFAULT '',
                voice_source TEXT DEFAULT '',
                template TEXT DEFAULT 'cutaway_explainer',
                video_kind TEXT DEFAULT 'short',
                parent_video_id TEXT DEFAULT NULL,
                youtube_video_id TEXT DEFAULT '',
                youtube_url TEXT DEFAULT '',
                upload_error TEXT DEFAULT '',
                upload_retries INTEGER DEFAULT 0,
                approved_at TEXT DEFAULT NULL,
                published_at TEXT DEFAULT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT DEFAULT 'info',
                source TEXT DEFAULT 'system',
                message TEXT NOT NULL,
                video_id TEXT DEFAULT NULL,
                topic_id TEXT DEFAULT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS runtime_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS processed_actions (
                action_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL
            );
            """
        )
        # Safe additive migrations for existing databases
        existing_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(videos)").fetchall()
        }
        if "template" not in existing_cols:
            conn.execute("ALTER TABLE videos ADD COLUMN template TEXT DEFAULT 'cutaway_explainer'")
        if "video_kind" not in existing_cols:
            conn.execute("ALTER TABLE videos ADD COLUMN video_kind TEXT DEFAULT 'long'")
        if "parent_video_id" not in existing_cols:
            conn.execute("ALTER TABLE videos ADD COLUMN parent_video_id TEXT DEFAULT NULL")


def log_event(
    message: str,
    level: str = "info",
    source: str = "system",
    video_id: str | None = None,
    topic_id: str | None = None,
) -> None:
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO events (level, source, message, video_id, topic_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (level, source, message, video_id, topic_id, utc_now()),
        )


def get_runtime_settings() -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute("SELECT key, value FROM runtime_settings").fetchall()
    result: dict[str, Any] = {}
    for row in rows:
        try:
            result[row["key"]] = json.loads(row["value"])
        except json.JSONDecodeError:
            result[row["key"]] = row["value"]
    return result


def set_runtime_setting(key: str, value: Any) -> None:
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO runtime_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
            """,
            (key, json.dumps(value), utc_now()),
        )


def create_topic(payload: dict[str, Any]) -> dict[str, Any]:
    topic_id = str(uuid.uuid4())[:12]
    now = utc_now()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO topics (
                id, title, notes, category, template, format, theme, voice,
                target_seconds, privacy, status, priority, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?)
            """,
            (
                topic_id,
                payload["title"].strip(),
                payload.get("notes", "").strip(),
                payload.get("category", "General").strip() or "General",
                payload.get("template", "explainer"),
                payload.get("format", "9x16"),
                payload.get("theme", "slate_amber"),
                payload.get("voice", "en-US-AndrewNeural"),
                min(58, max(20, int(payload.get("target_seconds", 45)))),
                payload.get("privacy", "unlisted"),
                int(payload.get("priority", 0)),
                now,
                now,
            ),
        )
    log_event(f"Topic queued: {payload['title'].strip()}", source="queue", topic_id=topic_id)
    return get_topic(topic_id)  # type: ignore[return-value]


def list_topics(status: str | None = None) -> list[dict[str, Any]]:
    with db_session() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM topics WHERE status=? ORDER BY priority DESC, created_at ASC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM topics ORDER BY CASE status WHEN 'generating' THEN 0 WHEN 'queued' THEN 1 WHEN 'failed' THEN 2 ELSE 3 END, priority DESC, created_at DESC"
            ).fetchall()
    return [dict(r) for r in rows]


def get_topic(topic_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM topics WHERE id=?", (topic_id,)).fetchone()
    return dict(row) if row else None


def update_topic(topic_id: str, **fields: Any) -> dict[str, Any] | None:
    if not fields:
        return get_topic(topic_id)
    fields["updated_at"] = utc_now()
    columns = ", ".join(f"{k}=?" for k in fields)
    values = list(fields.values()) + [topic_id]
    with db_session() as conn:
        conn.execute(f"UPDATE topics SET {columns} WHERE id=?", values)
    return get_topic(topic_id)


def delete_topic(topic_id: str) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM topics WHERE id=?", (topic_id,))
    return cur.rowcount > 0


def next_queued_topic() -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT * FROM topics
            WHERE status='queued'
            ORDER BY priority DESC, created_at ASC
            LIMIT 1
            """
        ).fetchone()
    return dict(row) if row else None


def _row_to_video(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["tags"] = json.loads(d.pop("tags_json", "[]") or "[]")
    except json.JSONDecodeError:
        d["tags"] = []
    try:
        d["storyboard"] = json.loads(d.pop("storyboard_json", "{}") or "{}")
    except json.JSONDecodeError:
        d["storyboard"] = {}
    return d


def create_video_record(
    topic: dict[str, Any],
    status: str = "generating",
    stage_label: str = "Preparing storyboard",
    video_kind: str = "short",
    parent_video_id: str | None = None,
) -> dict[str, Any]:
    video_id = str(uuid.uuid4())[:12]
    now = utc_now()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO videos (
                id, topic_id, title, format, theme, voice, privacy,
                template, video_kind, parent_video_id,
                status, progress, stage_label, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                video_id,
                topic.get("id"),
                topic["title"],
                "9x16",
                topic.get("theme", "slate_amber"),
                topic.get("voice", "en-US-AndrewNeural"),
                topic.get("privacy", "unlisted"),
                topic.get("template", "cutaway_explainer"),
                video_kind,
                parent_video_id,
                status,
                stage_label,
                now,
                now,
            ),
        )
    return get_video(video_id)  # type: ignore[return-value]


def get_video(video_id: str) -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
    return _row_to_video(row) if row else None


def list_videos(status: str | None = None, kind: str | None = None) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if status and status != "all":
        clauses.append("status=?")
        params.append(status)
    if kind in ("long", "short"):
        clauses.append("video_kind=?")
        params.append(kind)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM videos
            {where}
            ORDER BY CASE status
                WHEN 'pending_review' THEN 0
                WHEN 'generating' THEN 1
                WHEN 'uploading' THEN 2
                WHEN 'approved' THEN 3
                WHEN 'upload_failed' THEN 4
                WHEN 'published' THEN 5
                WHEN 'rejected' THEN 6
                ELSE 7
            END, updated_at DESC
            """,
            params,
        ).fetchall()
    return [_row_to_video(r) for r in rows]


def list_child_shorts(parent_video_id: str) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM videos WHERE parent_video_id=? ORDER BY created_at ASC",
            (parent_video_id,),
        ).fetchall()
    return [_row_to_video(r) for r in rows]


def update_video(video_id: str, **fields: Any) -> dict[str, Any] | None:
    if not fields:
        return get_video(video_id)
    mapped: dict[str, Any] = {}
    for k, v in fields.items():
        if k == "tags":
            mapped["tags_json"] = json.dumps(v)
        elif k == "storyboard":
            mapped["storyboard_json"] = json.dumps(v)
        else:
            mapped[k] = v
    mapped["updated_at"] = utc_now()
    columns = ", ".join(f"{k}=?" for k in mapped)
    values = list(mapped.values()) + [video_id]
    with db_session() as conn:
        conn.execute(f"UPDATE videos SET {columns} WHERE id=?", values)
    return get_video(video_id)


def delete_video(video_id: str) -> bool:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM videos WHERE id=?", (video_id,))
    return cur.rowcount > 0


def next_approved_video() -> dict[str, Any] | None:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT * FROM videos
            WHERE status='approved'
            ORDER BY approved_at ASC, updated_at ASC
            LIMIT 1
            """
        ).fetchone()
    return _row_to_video(row) if row else None


def mark_action_processed(action_id: str) -> bool:
    """Return True if action_id is new and marked, False if already processed."""
    with db_session() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO processed_actions (action_id, created_at) VALUES (?, ?)",
            (action_id, utc_now()),
        )
    return cur.rowcount > 0


def list_events(limit: int = 50) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_status_counts() -> dict[str, int]:
    with db_session() as conn:
        video_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM videos GROUP BY status"
        ).fetchall()
        topic_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM topics GROUP BY status"
        ).fetchall()
    counts = {
        "queued_topics": 0,
        "generating": 0,
        "pending_review": 0,
        "approved": 0,
        "uploading": 0,
        "published": 0,
        "rejected": 0,
        "failed": 0,
    }
    for r in topic_rows:
        if r["status"] == "queued":
            counts["queued_topics"] = r["cnt"]
        elif r["status"] == "failed":
            counts["failed"] += r["cnt"]
    for r in video_rows:
        st = r["status"]
        if st in counts:
            counts[st] = r["cnt"]
        elif st in ("upload_failed", "generation_failed"):
            counts["failed"] += r["cnt"]
    return counts


def reset_interrupted_jobs() -> None:
    """Recover jobs left in generating/uploading state after a crash or reboot."""
    with db_session() as conn:
        conn.execute(
            "UPDATE topics SET status='queued', updated_at=? WHERE status='generating'",
            (utc_now(),),
        )
        conn.execute(
            "UPDATE videos SET status='approved', stage_label='Waiting to resume upload', updated_at=? WHERE status='uploading'",
            (utc_now(),),
        )
