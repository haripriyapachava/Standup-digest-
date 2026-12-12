"""Persistence and database-error logging tests."""

import json
import re
import sqlite3
from pathlib import Path

import pytest

from app.database import (
    complete_workflow_execution,
    get_latest_digest,
    get_mock_notification_record,
    get_pending_employee_updates,
    get_processed_employee_events,
    get_submitted_employee_updates,
    get_workflow_history,
    mark_employee_updates_processed,
    save_submitted_employee_update,
    save_mock_notification_record,
    save_processed_events,
    start_workflow_execution,
)
from app.logger import configure_logging, get_logger


def _sample_event() -> dict[str, object]:
    return {
        "event_id": "db-event-001",
        "employee_name": "Morgan Example",
        "completed_tasks": ["Reviewed local tests"],
        "ongoing_tasks": ["Checking SQLite persistence"],
        "blockers": [],
        "status": "in_progress",
        "timestamp": "2026-12-12T10:00:00+05:30",
    }


def test_workflow_events_and_digest_persist_and_duplicate_events_are_ignored(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "workflow.sqlite"
    execution_id = start_workflow_execution(
        database_path,
        started_at="2026-12-12T04:30:00+00:00",
    )
    event = _sample_event()

    assert save_processed_events(execution_id, [event, event], database_path) == (
        1,
        1,
    )
    assert save_processed_events(execution_id, [event], database_path) == (0, 1)

    digest = {"title": "DAILY STANDUP DIGEST", "total_employees": 1}
    complete_workflow_execution(
        execution_id,
        status="completed",
        valid_event_count=1,
        invalid_event_count=0,
        digest=digest,
        completed_at="2026-12-12T04:31:00+00:00",
        database_path=database_path,
    )

    history = get_workflow_history(database_path=database_path)
    persisted_events = get_processed_employee_events(execution_id, database_path)

    assert len(history) == 1
    assert history[0]["status"] == "completed"
    assert history[0]["valid_event_count"] == 1
    assert history[0]["started_at"] == "2026-12-12T04:30:00+00:00"
    assert history[0]["completed_at"] == "2026-12-12T04:31:00+00:00"
    assert history[0]["digest"] == digest
    assert get_latest_digest(database_path) == digest
    assert len(persisted_events) == 1
    assert persisted_events[0]["event_id"] == "db-event-001"


def test_submitted_employee_updates_persist_and_mark_processed(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "submitted.sqlite"
    update = _sample_event()

    assert save_submitted_employee_update(update, database_path) is True
    assert save_submitted_employee_update(update, database_path) is False
    assert get_pending_employee_updates(database_path) == [update]

    submitted = get_submitted_employee_updates(database_path=database_path)
    assert len(submitted) == 1
    assert submitted[0]["event_id"] == update["event_id"]
    assert submitted[0]["processing_status"] == "pending"

    assert mark_employee_updates_processed(
        [update["event_id"]], database_path
    ) == 1
    assert get_pending_employee_updates(database_path) == []
    assert get_submitted_employee_updates(database_path=database_path)[0][
        "processing_status"
    ] == "processed"


def test_existing_execution_history_is_migrated_without_deletion(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "legacy.sqlite"
    connection = sqlite3.connect(database_path)
    try:
        connection.execute(
            """
            CREATE TABLE workflow_executions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                executed_at TEXT NOT NULL,
                status TEXT NOT NULL,
                digest_json TEXT
            )
            """
        )
        connection.execute(
            """
            INSERT INTO workflow_executions
                (executed_at, status, digest_json)
            VALUES (?, ?, ?)
            """,
            (
                "2026-12-11T00:00:00+00:00",
                "completed",
                json.dumps({"title": "Previous digest"}),
            ),
        )
        connection.execute(
            """
            CREATE TABLE processed_employee_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                execution_id INTEGER NOT NULL,
                event_id TEXT NOT NULL,
                employee_name TEXT NOT NULL,
                completed_tasks_json TEXT NOT NULL,
                ongoing_tasks_json TEXT NOT NULL,
                blockers_json TEXT NOT NULL,
                status TEXT NOT NULL,
                event_timestamp TEXT NOT NULL,
                processed_at TEXT NOT NULL,
                UNIQUE (execution_id, event_id)
            )
            """
        )
        connection.execute(
            """
            INSERT INTO processed_employee_events (
                execution_id, event_id, employee_name, completed_tasks_json,
                ongoing_tasks_json, blockers_json, status, event_timestamp,
                processed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                "legacy-event-001",
                "Legacy Example",
                "[]",
                "[]",
                "[]",
                "completed",
                "2026-12-11T09:00:00Z",
                "2026-12-11T09:00:01+00:00",
            ),
        )
        connection.commit()
    finally:
        connection.close()

    history = get_workflow_history(database_path=database_path)

    assert len(history) == 1
    assert history[0]["status"] == "completed"
    assert history[0]["started_at"] == "2026-12-11T00:00:00+00:00"
    assert history[0]["digest"] == {"title": "Previous digest"}
    assert len(get_processed_employee_events(1, database_path)) == 1

    next_execution_id = start_workflow_execution(database_path)
    assert save_processed_events(
        next_execution_id,
        [_sample_event() | {"event_id": "legacy-event-001"}],
        database_path,
    ) == (0, 1)
    assert get_processed_employee_events(1, database_path)[0]["event_id"] == (
        "legacy-event-001"
    )
    assert get_processed_employee_events(next_execution_id, database_path) == []


def test_notification_approval_and_attempts_persist(tmp_path: Path) -> None:
    database_path = tmp_path / "notifications.sqlite"
    record = {
        "notification_id": "notification-001",
        "created_at": "2026-12-12T04:30:00+00:00",
        "recipient": "manager (simulated)",
        "digest": {"title": "DAILY STANDUP DIGEST"},
        "status": "failed",
        "approved": True,
        "approval_timestamp": "2026-12-12T04:31:00+00:00",
        "attempts": [
            {
                "attempt_number": 1,
                "max_attempts": 1,
                "result": "simulated_temporary_failure",
                "success": False,
                "timestamp": "2026-12-12T04:31:01+00:00",
            }
        ],
        "final_failure_details": {
            "code": "SIMULATED_RETRY_EXHAUSTED",
            "attempts_made": 1,
        },
    }

    save_mock_notification_record(record, database_path)
    persisted = get_mock_notification_record(
        "notification-001",
        database_path,
    )

    assert persisted == record


def test_database_failure_is_logged_without_suppressing_error(
    tmp_path: Path,
) -> None:
    log_path = tmp_path / "logs" / "execution.log"
    app_logger = configure_logging(log_path)
    custom_handler = next(
        handler
        for handler in app_logger.handlers
        if getattr(handler, "_standup_log_path", None) == str(log_path.resolve())
    )

    try:
        with pytest.raises(sqlite3.IntegrityError):
            save_processed_events(
                999,
                [_sample_event()],
                tmp_path / "broken-foreign-key.sqlite",
            )
        custom_handler.flush()
        contents = log_path.read_text(encoding="utf-8")
    finally:
        app_logger.removeHandler(custom_handler)
        custom_handler.close()

    assert "SQLite database operation failed." in contents
    assert "db-event-001" not in contents


def test_execution_log_uses_utc_and_redacts_secret_values(
    tmp_path: Path,
) -> None:
    log_path = tmp_path / "logs" / "execution.log"
    app_logger = configure_logging(log_path)
    custom_handler = next(
        handler
        for handler in app_logger.handlers
        if getattr(handler, "_standup_log_path", None) == str(log_path.resolve())
    )

    try:
        get_logger("test").info(
            "password='TEST_ONLY_PASSWORD' api_key=TEST_ONLY_KEY "
            "client_secret=TEST_ONLY_CLIENT_SECRET "
            "Authorization: Bearer TEST_ONLY_TOKEN"
        )
        custom_handler.flush()
        contents = log_path.read_text(encoding="utf-8")
    finally:
        app_logger.removeHandler(custom_handler)
        custom_handler.close()

    assert re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", contents)
    assert "TEST_ONLY_PASSWORD" not in contents
    assert "TEST_ONLY_KEY" not in contents
    assert "TEST_ONLY_CLIENT_SECRET" not in contents
    assert "TEST_ONLY_TOKEN" not in contents
    assert "[REDACTED]" in contents
