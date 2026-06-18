import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DATABASE_PATH = Path("data/attempts.db")

DEFAULT_DAILY_TARGETS = {
    "Lectures": 2.0,
    "LeetCode": 5.0,
    "ML Theory": 1.0,
    "ML Project Practice": 1.0,
}

DEFAULT_WEEKLY_TARGETS = {
    "Lectures": 10.0,
    "LeetCode": 10.0,
    "ML Theory": 1.0,
    "ML Project Practice": 3.0,
}


def get_connection() -> sqlite3.Connection:
    """Create a connection to the local SQLite database."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DATABASE_PATH)


def initialize_database() -> None:
    """Create the app database tables if they do not already exist."""
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                problem_id TEXT NOT NULL,
                user_answer TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS leetcode_progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                easy_solved INTEGER NOT NULL,
                medium_solved INTEGER NOT NULL,
                hard_solved INTEGER NOT NULL,
                total_solved INTEGER NOT NULL,
                recent_activity TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS leetcode_progress_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                total_solved INTEGER NOT NULL,
                easy_solved INTEGER NOT NULL,
                medium_solved INTEGER NOT NULL,
                hard_solved INTEGER NOT NULL,
                acceptance_rate REAL,
                snapshot_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_plan (
                id INTEGER PRIMARY KEY,
                date TEXT NOT NULL,
                activity TEXT NOT NULL,
                target REAL NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_progress (
                id INTEGER PRIMARY KEY,
                date TEXT NOT NULL,
                activity TEXT NOT NULL,
                completed REAL NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS weekly_goals (
                id INTEGER PRIMARY KEY,
                week_start TEXT NOT NULL,
                activity TEXT NOT NULL,
                target REAL NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ml_lectures (
                id TEXT PRIMARY KEY,
                course TEXT,
                lecture_number INTEGER,
                title TEXT,
                topic TEXT,
                pdf_url TEXT,
                source_url TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ml_lecture_progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lecture_id TEXT,
                status TEXT,
                marked_read_at TEXT,
                UNIQUE(lecture_id)
            )
            """
        )
        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_daily_plan_date_activity
            ON daily_plan (date, activity)
            """
        )
        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_daily_progress_date_activity
            ON daily_progress (date, activity)
            """
        )
        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_weekly_goals_week_activity
            ON weekly_goals (week_start, activity)
            """
        )


def save_attempt(problem_id: str, user_answer: str) -> None:
    """Save one user attempt for a problem."""
    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO attempts (problem_id, user_answer, created_at)
            VALUES (?, ?, ?)
            """,
            (problem_id, user_answer, created_at),
        )


def save_leetcode_progress(username: str, progress: dict) -> None:
    """Save one LeetCode progress snapshot."""
    created_at = datetime.now(timezone.utc).isoformat()
    recent_activity = json.dumps(progress.get("recent_activity", []))

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO leetcode_progress (
                username,
                easy_solved,
                medium_solved,
                hard_solved,
                total_solved,
                recent_activity,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                username,
                progress.get("easy_solved", 0),
                progress.get("medium_solved", 0),
                progress.get("hard_solved", 0),
                progress.get("total_solved", 0),
                recent_activity,
                created_at,
            ),
        )


def save_leetcode_progress_snapshot(username: str, snapshot: dict) -> None:
    """Save a detailed LeetCode progress snapshot."""
    created_at = datetime.now(timezone.utc).isoformat()
    metrics = snapshot["metrics"]
    snapshot_json = json.dumps(snapshot)

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO leetcode_progress_snapshots (
                username,
                total_solved,
                easy_solved,
                medium_solved,
                hard_solved,
                acceptance_rate,
                snapshot_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                username,
                metrics["total_solved"],
                metrics["easy_solved"],
                metrics["medium_solved"],
                metrics["hard_solved"],
                metrics["acceptance_rate"],
                snapshot_json,
                created_at,
            ),
        )


def ensure_default_daily_plan(date: str) -> None:
    """Insert the default daily plan for a date when it does not exist."""
    with get_connection() as connection:
        for activity, target in DEFAULT_DAILY_TARGETS.items():
            connection.execute(
                """
                INSERT OR IGNORE INTO daily_plan (date, activity, target)
                VALUES (?, ?, ?)
                """,
                (date, activity, target),
            )


def ensure_default_weekly_goals(week_start: str) -> None:
    """Insert or update the default weekly goals for a week."""
    with get_connection() as connection:
        for activity, target in DEFAULT_WEEKLY_TARGETS.items():
            connection.execute(
                """
                INSERT INTO weekly_goals (week_start, activity, target)
                VALUES (?, ?, ?)
                ON CONFLICT(week_start, activity)
                DO UPDATE SET target = excluded.target
                """,
                (week_start, activity, target),
            )


def get_daily_plan(date: str) -> list[dict[str, Any]]:
    """Return the daily plan rows for a date."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT date, activity, target
            FROM daily_plan
            WHERE date = ?
            ORDER BY activity
            """,
            (date,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_daily_progress(date: str) -> list[dict[str, Any]]:
    """Return saved progress rows for a date."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT date, activity, completed, updated_at
            FROM daily_progress
            WHERE date = ?
            ORDER BY activity
            """,
            (date,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_daily_progress_between(start_date: str, end_date: str) -> list[dict[str, Any]]:
    """Return progress rows between two dates, inclusive."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT date, activity, completed, updated_at
            FROM daily_progress
            WHERE date BETWEEN ? AND ?
            ORDER BY date, activity
            """,
            (start_date, end_date),
        ).fetchall()

    return [dict(row) for row in rows]


def get_all_daily_progress() -> list[dict[str, Any]]:
    """Return all saved manual progress rows."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT date, activity, completed, updated_at
            FROM daily_progress
            ORDER BY date, activity
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_weekly_goals(week_start: str) -> list[dict[str, Any]]:
    """Return weekly goal rows for a week."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT week_start, activity, target
            FROM weekly_goals
            WHERE week_start = ?
            ORDER BY activity
            """,
            (week_start,),
        ).fetchall()

    return [dict(row) for row in rows]


def save_daily_progress(date: str, activity: str, completed: float) -> None:
    """Insert or update today's completed progress for one activity."""
    updated_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO daily_progress (date, activity, completed, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(date, activity)
            DO UPDATE SET
                completed = excluded.completed,
                updated_at = excluded.updated_at
            """,
            (date, activity, completed, updated_at),
        )


def get_ml_lecture_count() -> int:
    """Return the number of ML theory lectures saved in SQLite."""
    with get_connection() as connection:
        row = connection.execute("SELECT COUNT(*) FROM ml_lectures").fetchone()

    return int(row[0])


def insert_ml_lectures(lectures: list[dict[str, Any]]) -> None:
    """Insert or update ML theory lecture metadata."""
    with get_connection() as connection:
        for lecture in lectures:
            connection.execute(
                """
                INSERT INTO ml_lectures (
                    id,
                    course,
                    lecture_number,
                    title,
                    topic,
                    pdf_url,
                    source_url
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id)
                DO UPDATE SET
                    course = excluded.course,
                    lecture_number = excluded.lecture_number,
                    title = excluded.title,
                    topic = excluded.topic,
                    pdf_url = excluded.pdf_url,
                    source_url = excluded.source_url
                """,
                (
                    lecture["id"],
                    lecture["course"],
                    lecture["lecture_number"],
                    lecture["title"],
                    lecture["topic"],
                    lecture["pdf_url"],
                    lecture["source_url"],
                ),
            )


def get_ml_lectures_with_progress() -> list[dict[str, Any]]:
    """Return ML lectures together with their read status."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT
                ml_lectures.id,
                ml_lectures.course,
                ml_lectures.lecture_number,
                ml_lectures.title,
                ml_lectures.topic,
                ml_lectures.pdf_url,
                ml_lectures.source_url,
                COALESCE(ml_lecture_progress.status, 'unread') AS status,
                ml_lecture_progress.marked_read_at
            FROM ml_lectures
            LEFT JOIN ml_lecture_progress
                ON ml_lectures.id = ml_lecture_progress.lecture_id
            ORDER BY ml_lectures.course, ml_lectures.lecture_number
            """
        ).fetchall()

    return [dict(row) for row in rows]


def mark_ml_lecture_read(lecture_id: str) -> bool:
    """Mark a lecture as read. Return True only when it was newly marked."""
    marked_read_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO ml_lecture_progress (
                lecture_id,
                status,
                marked_read_at
            )
            VALUES (?, 'read', ?)
            """,
            (lecture_id, marked_read_at),
        )

    return cursor.rowcount > 0


def get_ml_theory_completed_between(start_date: str, end_date: str) -> list[dict[str, Any]]:
    """Return ML theory lectures marked read between two dates, inclusive."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT DATE(marked_read_at) AS date, COUNT(*) AS completed
            FROM ml_lecture_progress
            WHERE status = 'read'
                AND DATE(marked_read_at) BETWEEN ? AND ?
            GROUP BY DATE(marked_read_at)
            ORDER BY DATE(marked_read_at)
            """,
            (start_date, end_date),
        ).fetchall()

    return [dict(row) for row in rows]


def get_all_ml_theory_completed() -> list[dict[str, Any]]:
    """Return all ML theory lectures marked as read grouped by day."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT DATE(marked_read_at) AS date, COUNT(*) AS completed
            FROM ml_lecture_progress
            WHERE status = 'read'
            GROUP BY DATE(marked_read_at)
            ORDER BY DATE(marked_read_at)
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_leetcode_snapshots_between(start_date: str, end_date: str) -> list[dict[str, Any]]:
    """Return saved LeetCode snapshots between two dates, inclusive."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT
                DATE(created_at) AS date,
                total_solved,
                easy_solved,
                medium_solved,
                hard_solved,
                acceptance_rate,
                snapshot_json,
                created_at
            FROM leetcode_progress_snapshots
            WHERE DATE(created_at) BETWEEN ? AND ?
            ORDER BY created_at
            """,
            (start_date, end_date),
        ).fetchall()

    return [dict(row) for row in rows]


def get_all_leetcode_snapshots() -> list[dict[str, Any]]:
    """Return all saved LeetCode snapshots."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT
                DATE(created_at) AS date,
                total_solved,
                easy_solved,
                medium_solved,
                hard_solved,
                acceptance_rate,
                snapshot_json,
                created_at
            FROM leetcode_progress_snapshots
            ORDER BY created_at
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_latest_leetcode_snapshot_before(date_text: str) -> dict[str, Any] | None:
    """Return the latest LeetCode snapshot before a date."""
    with get_connection() as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT
                DATE(created_at) AS date,
                total_solved,
                easy_solved,
                medium_solved,
                hard_solved,
                acceptance_rate,
                created_at
            FROM leetcode_progress_snapshots
            WHERE DATE(created_at) < ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (date_text,),
        ).fetchone()

    if row is None:
        return None

    return dict(row)
