"""Persist workflow, employee event, digest, and mock notification records."""

import json
import os
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.logger import get_logger

DEFAULT_DATABASE_PATH = (
    Path(__file__).resolve().parents[1] / "outputs" / "standup_digest.db"
)
logger = get_logger("database")


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_database_path(database_path: str | Path | None = None) -> Path:
    if database_path is not None:
        return Path(database_path)
    configured_path = os.environ.get("DATABASE_PATH")
    if configured_path:
        return Path(configured_path)
    return DEFAULT_DATABASE_PATH


def _create_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS workflow_executions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            executed_at TEXT NOT NULL,
            status TEXT NOT NULL,
            digest_json TEXT,
            started_at TEXT,
            completed_at TEXT,
            valid_event_count INTEGER NOT NULL DEFAULT 0,
            invalid_event_count INTEGER NOT NULL DEFAULT 0,
            failure_details_json TEXT
        )
        """
    )

    existing_columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(workflow_executions)")
    }
    new_columns = {
        "started_at": "TEXT",
        "completed_at": "TEXT",
        "valid_event_count": "INTEGER NOT NULL DEFAULT 0",
        "invalid_event_count": "INTEGER NOT NULL DEFAULT 0",
        "failure_details_json": "TEXT",
    }
    for column, definition in new_columns.items():
        if column not in existing_columns:
            connection.execute(
                f"ALTER TABLE workflow_executions ADD COLUMN {column} {definition}"
            )

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS processed_employee_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            execution_id INTEGER NOT NULL
                REFERENCES workflow_executions(id) ON DELETE CASCADE,
            event_id TEXT NOT NULL,
            employee_name TEXT NOT NULL,
            completed_tasks_json TEXT NOT NULL,
            ongoing_tasks_json TEXT NOT NULL,
            blockers_json TEXT NOT NULL,
            status TEXT NOT NULL,
            event_timestamp TEXT NOT NULL,
            processed_at TEXT NOT NULL,
            UNIQUE (execution_id, event_id)
        );

        CREATE TABLE IF NOT EXISTS processed_event_ids (
            event_id TEXT PRIMARY KEY,
            first_execution_id INTEGER NOT NULL
                REFERENCES workflow_executions(id),
            first_processed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS submitted_employee_updates (
            event_id TEXT PRIMARY KEY,
            update_json TEXT NOT NULL,
            submitted_at TEXT NOT NULL,
            processing_status TEXT NOT NULL DEFAULT 'pending'
                CHECK (processing_status IN ('pending', 'processed')),
            processed_at TEXT
        );

        INSERT OR IGNORE INTO processed_event_ids (
            event_id, first_execution_id, first_processed_at
        )
        SELECT event_id, MIN(execution_id), MIN(processed_at)
        FROM processed_employee_events
        GROUP BY event_id;

        CREATE TABLE IF NOT EXISTS generated_daily_digests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            execution_id INTEGER NOT NULL UNIQUE
                REFERENCES workflow_executions(id) ON DELETE CASCADE,
            generated_at TEXT NOT NULL,
            digest_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS mock_notification_approvals (
            notification_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            recipient TEXT NOT NULL,
            digest_json TEXT NOT NULL,
            notification_status TEXT NOT NULL,
            approved INTEGER NOT NULL DEFAULT 0,
            approval_timestamp TEXT,
            final_failure_details_json TEXT
        );

        CREATE TABLE IF NOT EXISTS mock_notification_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notification_id TEXT NOT NULL
                REFERENCES mock_notification_approvals(notification_id)
                ON DELETE CASCADE,
            attempt_number INTEGER NOT NULL,
            max_attempts INTEGER NOT NULL,
            result TEXT NOT NULL,
            success INTEGER NOT NULL,
            attempted_at TEXT NOT NULL,
            UNIQUE (notification_id, attempt_number)
        );
        """
    )


@contextmanager
def _database(
    database_path: str | Path | None = None,
) -> Iterator[sqlite3.Connection]:
    path = _resolve_database_path(database_path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=5.0)
    except (OSError, sqlite3.Error):
        logger.exception("Could not open the local SQLite database.")
        raise

    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        _create_schema(connection)
        yield connection
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
        logger.exception("SQLite database operation failed.")
        raise
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def start_workflow_execution(
    database_path: str | Path | None = None,
    started_at: str | None = None,
) -> int:
    """Create a running workflow record and return its database ID."""
    timestamp = started_at or _utc_timestamp()
    with _database(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO workflow_executions (executed_at, started_at, status)
            VALUES (?, ?, ?)
            """,
            (timestamp, timestamp, "running"),
        )
        return int(cursor.lastrowid)


def complete_workflow_execution(
    execution_id: int,
    *,
    status: str,
    valid_event_count: int,
    invalid_event_count: int,
    digest: Mapping[str, Any] | None = None,
    failure_details: Mapping[str, Any] | None = None,
    completed_at: str | None = None,
    database_path: str | Path | None = None,
) -> None:
    """Complete an execution and persist its digest, if one was generated."""
    completion_time = completed_at or _utc_timestamp()
    digest_json = (
        json.dumps(digest, ensure_ascii=False) if digest is not None else None
    )
    failure_json = (
        json.dumps(failure_details, ensure_ascii=False)
        if failure_details is not None
        else None
    )
    with _database(database_path) as connection:
        cursor = connection.execute(
            """
            UPDATE workflow_executions
            SET status = ?,
                completed_at = ?,
                valid_event_count = ?,
                invalid_event_count = ?,
                digest_json = ?,
                failure_details_json = ?
            WHERE id = ?
            """,
            (
                status,
                completion_time,
                valid_event_count,
                invalid_event_count,
                digest_json,
                failure_json,
                execution_id,
            ),
        )
        if cursor.rowcount != 1:
            raise ValueError(f"Workflow execution {execution_id} was not found.")

        if digest is not None:
            connection.execute(
                """
                INSERT INTO generated_daily_digests
                    (execution_id, generated_at, digest_json)
                VALUES (?, ?, ?)
                ON CONFLICT(execution_id) DO UPDATE SET
                    generated_at = excluded.generated_at,
                    digest_json = excluded.digest_json
                """,
                (execution_id, completion_time, digest_json),
            )


def save_processed_events(
    execution_id: int,
    events: Sequence[Mapping[str, Any]],
    database_path: str | Path | None = None,
) -> tuple[int, int]:
    """Insert valid event IDs once globally; return inserted and skipped counts."""
    inserted = 0
    skipped = 0
    processed_at = _utc_timestamp()
    with _database(database_path) as connection:
        for event in events:
            registry_cursor = connection.execute(
                """
                INSERT OR IGNORE INTO processed_event_ids (
                    event_id, first_execution_id, first_processed_at
                )
                VALUES (?, ?, ?)
                """,
                (event["event_id"], execution_id, processed_at),
            )
            if registry_cursor.rowcount == 0:
                skipped += 1
                logger.warning(
                    "Duplicate event submission ignored execution_id=%d.",
                    execution_id,
                )
                continue

            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO processed_employee_events (
                    execution_id, event_id, employee_name,
                    completed_tasks_json, ongoing_tasks_json, blockers_json,
                    status, event_timestamp, processed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    execution_id,
                    event["event_id"],
                    event["employee_name"],
                    json.dumps(event["completed_tasks"], ensure_ascii=False),
                    json.dumps(event["ongoing_tasks"], ensure_ascii=False),
                    json.dumps(event["blockers"], ensure_ascii=False),
                    event["status"],
                    event["timestamp"],
                    processed_at,
                ),
            )
            if cursor.rowcount == 1:
                inserted += 1
            else:
                skipped += 1
                logger.warning(
                    "Duplicate processed event ignored execution_id=%d.",
                    execution_id,
                )
    return inserted, skipped


def get_processed_employee_events(
    execution_id: int,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Retrieve processed employee events for one workflow execution."""
    with _database(database_path) as connection:
        rows = connection.execute(
            """
            SELECT event_id, employee_name, completed_tasks_json,
                   ongoing_tasks_json, blockers_json, status, event_timestamp,
                   processed_at
            FROM processed_employee_events
            WHERE execution_id = ?
            ORDER BY id
            """,
            (execution_id,),
        ).fetchall()
    return [
        {
            "event_id": row["event_id"],
            "employee_name": row["employee_name"],
            "completed_tasks": json.loads(row["completed_tasks_json"]),
            "ongoing_tasks": json.loads(row["ongoing_tasks_json"]),
            "blockers": json.loads(row["blockers_json"]),
            "status": row["status"],
            "timestamp": row["event_timestamp"],
            "processed_at": row["processed_at"],
        }
        for row in rows
    ]


def save_submitted_employee_update(
    update: Mapping[str, Any],
    database_path: str | Path | None = None,
) -> bool:
    """Persist a validated employee update for the next workflow execution."""
    event_id = update["event_id"]
    serialized_update = json.dumps(update, ensure_ascii=False)
    submitted_at = _utc_timestamp()
    with _database(database_path) as connection:
        processed = connection.execute(
            "SELECT 1 FROM processed_event_ids WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        if processed is not None:
            return False

        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO submitted_employee_updates (
                event_id, update_json, submitted_at, processing_status
            )
            VALUES (?, ?, ?, 'pending')
            """,
            (event_id, serialized_update, submitted_at),
        )
        return cursor.rowcount == 1


def get_submitted_employee_updates(
    limit: int = 100,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return user-submitted updates, newest submission first."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200.")

    with _database(database_path) as connection:
        rows = connection.execute(
            """
            SELECT update_json, submitted_at, processing_status, processed_at
            FROM submitted_employee_updates
            ORDER BY submitted_at DESC, event_id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            **json.loads(row["update_json"]),
            "source": "submitted",
            "submitted_at": row["submitted_at"],
            "processing_status": row["processing_status"],
            "processed_at": row["processed_at"],
        }
        for row in rows
    ]


def get_pending_employee_updates(
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return validated updates that have not yet entered a workflow run."""
    with _database(database_path) as connection:
        rows = connection.execute(
            """
            SELECT update_json
            FROM submitted_employee_updates
            WHERE processing_status = 'pending'
            ORDER BY submitted_at, event_id
            """
        ).fetchall()
    return [json.loads(row["update_json"]) for row in rows]


def mark_employee_updates_processed(
    event_ids: Sequence[str],
    database_path: str | Path | None = None,
) -> int:
    """Mark submitted updates as processed after their workflow execution."""
    unique_event_ids = tuple(dict.fromkeys(event_ids))
    if not unique_event_ids:
        return 0

    placeholders = ", ".join("?" for _ in unique_event_ids)
    with _database(database_path) as connection:
        cursor = connection.execute(
            f"""
            UPDATE submitted_employee_updates
            SET processing_status = 'processed', processed_at = ?
            WHERE processing_status = 'pending'
              AND event_id IN ({placeholders})
            """,
            (_utc_timestamp(), *unique_event_ids),
        )
        return cursor.rowcount


def save_workflow_execution(
    workflow_result: Mapping[str, Any],
    database_path: str | Path | None = None,
) -> int:
    """Store a completed workflow result and return its execution ID."""
    execution_id = start_workflow_execution(database_path)
    events = workflow_result.get("valid_events", [])
    if isinstance(events, list):
        save_processed_events(execution_id, events, database_path)
    digest = workflow_result.get("daily_digest")
    complete_workflow_execution(
        execution_id,
        status=str(workflow_result.get("status", "unknown")),
        valid_event_count=len(events) if isinstance(events, list) else 0,
        invalid_event_count=len(workflow_result.get("invalid_events", [])),
        digest=digest if isinstance(digest, Mapping) else None,
        database_path=database_path,
    )
    return execution_id


def get_workflow_history(
    limit: int = 20,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return recent workflow execution records, newest first."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100.")

    with _database(database_path) as connection:
        rows = connection.execute(
            """
            SELECT id, executed_at, started_at, completed_at, status,
                   valid_event_count, invalid_event_count, digest_json,
                   failure_details_json
            FROM workflow_executions
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "executed_at": row["executed_at"],
            "started_at": row["started_at"] or row["executed_at"],
            "completed_at": row["completed_at"],
            "status": row["status"],
            "valid_event_count": row["valid_event_count"],
            "invalid_event_count": row["invalid_event_count"],
            "digest": (
                json.loads(row["digest_json"])
                if row["digest_json"] is not None
                else None
            ),
            "failure_details": (
                json.loads(row["failure_details_json"])
                if row["failure_details_json"] is not None
                else None
            ),
        }
        for row in rows
    ]


def get_latest_digest(
    database_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return the most recently generated digest, if one has been recorded."""
    with _database(database_path) as connection:
        row = connection.execute(
            """
            SELECT digest_json
            FROM generated_daily_digests
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        if row is not None:
            return json.loads(row["digest_json"])

        legacy_row = connection.execute(
            """
            SELECT digest_json
            FROM workflow_executions
            WHERE digest_json IS NOT NULL
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
    return json.loads(legacy_row["digest_json"]) if legacy_row else None


def save_mock_notification_record(
    record: Mapping[str, Any],
    database_path: str | Path | None = None,
) -> None:
    """Persist approval state and all recorded attempts for a mock notification."""
    failure_details = record.get("final_failure_details")
    failure_json = (
        json.dumps(failure_details, ensure_ascii=False)
        if failure_details is not None
        else None
    )
    digest_json = json.dumps(record["digest"], ensure_ascii=False)
    with _database(database_path) as connection:
        connection.execute(
            """
            INSERT INTO mock_notification_approvals (
                notification_id, created_at, recipient, digest_json,
                notification_status, approved, approval_timestamp,
                final_failure_details_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(notification_id) DO UPDATE SET
                notification_status = excluded.notification_status,
                approved = excluded.approved,
                approval_timestamp = excluded.approval_timestamp,
                final_failure_details_json = excluded.final_failure_details_json
            """,
            (
                record["notification_id"],
                record["created_at"],
                record["recipient"],
                digest_json,
                record["status"],
                int(record["approved"]),
                record["approval_timestamp"],
                failure_json,
            ),
        )
        for attempt in record.get("attempts", []):
            connection.execute(
                """
                INSERT OR IGNORE INTO mock_notification_attempts (
                    notification_id, attempt_number, max_attempts, result,
                    success, attempted_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record["notification_id"],
                    attempt["attempt_number"],
                    attempt["max_attempts"],
                    attempt["result"],
                    int(attempt["success"]),
                    attempt["timestamp"],
                ),
            )


def get_mock_notification_record(
    notification_id: str,
    database_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Retrieve persisted approval state and attempt results."""
    with _database(database_path) as connection:
        row = connection.execute(
            """
            SELECT notification_id, created_at, recipient, digest_json,
                   notification_status, approved, approval_timestamp,
                   final_failure_details_json
            FROM mock_notification_approvals
            WHERE notification_id = ?
            """,
            (notification_id,),
        ).fetchone()
        if row is None:
            return None

        attempt_rows = connection.execute(
            """
            SELECT attempt_number, max_attempts, result, success, attempted_at
            FROM mock_notification_attempts
            WHERE notification_id = ?
            ORDER BY attempt_number
            """,
            (notification_id,),
        ).fetchall()

    return {
        "notification_id": row["notification_id"],
        "recipient": row["recipient"],
        "status": row["notification_status"],
        "approved": bool(row["approved"]),
        "approval_timestamp": row["approval_timestamp"],
        "digest": json.loads(row["digest_json"]),
        "attempts": [
            {
                "attempt_number": attempt["attempt_number"],
                "max_attempts": attempt["max_attempts"],
                "result": attempt["result"],
                "success": bool(attempt["success"]),
                "timestamp": attempt["attempted_at"],
            }
            for attempt in attempt_rows
        ],
        "final_failure_details": (
            json.loads(row["final_failure_details_json"])
            if row["final_failure_details_json"] is not None
            else None
        ),
        "created_at": row["created_at"],
    }
