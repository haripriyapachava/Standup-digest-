"""Starter tests for the standup digest workflow."""

import json
from datetime import date
from pathlib import Path

from fastapi import FastAPI

from app.database import get_processed_employee_events, get_workflow_history
from app.logger import configure_logging
from app.main import app
from app.workflow import run_workflow
from app.validator import validate_update, validate_updates


def test_app_is_created() -> None:
    """The application entry point exposes a FastAPI instance."""
    assert isinstance(app, FastAPI)


def test_sample_events_are_valid() -> None:
    """The provided synthetic events follow the update schema and use unique IDs."""
    events_path = Path(__file__).parents[1] / "sample-data" / "test-events.json"
    events = json.loads(events_path.read_text(encoding="utf-8"))

    assert len(events) >= 5
    assert validate_updates(events) == []


def test_validate_update_accepts_a_valid_update() -> None:
    update = {
        "event_id": "evt-test",
        "employee_name": "Sam Example",
        "completed_tasks": ["Finished a sample task"],
        "ongoing_tasks": [],
        "blockers": [],
        "status": "completed",
        "timestamp": "2026-12-12T09:00:00Z",
    }

    assert validate_update(update) == []


def test_validate_update_reports_missing_and_malformed_fields() -> None:
    update = {
        "event_id": "",
        "employee_name": "  ",
        "completed_tasks": ["   "],
        "ongoing_tasks": "not a list",
        "blockers": [],
        "status": [],
        "timestamp": "not-a-timestamp",
    }

    errors = validate_update(update)

    assert "event_id must be a non-empty string." in errors
    assert "employee_name must be a non-empty string." in errors
    assert "completed_tasks must be a list of non-empty strings." in errors
    assert "ongoing_tasks must be a list of non-empty strings." in errors
    assert any(error.startswith("status must be one of:") for error in errors)
    assert "timestamp must be a valid ISO 8601 date-time string." in errors


def test_validate_update_rejects_non_object_and_missing_fields() -> None:
    assert validate_update(["not", "an", "object"]) == [
        "Update must be a JSON object."
    ]

    errors = validate_update({})
    assert "Missing required field: event_id." in errors
    assert "Missing required field: timestamp." in errors


def test_validate_updates_rejects_duplicate_event_ids() -> None:
    update = {
        "event_id": "evt-duplicate",
        "employee_name": "Sam Example",
        "completed_tasks": [],
        "ongoing_tasks": [],
        "blockers": [],
        "status": "completed",
        "timestamp": "2026-12-12T09:00:00Z",
    }

    errors = validate_updates([update, update])

    assert "Update 1: Duplicate event_id: evt-duplicate." in errors
    assert validate_updates({"not": "a list"}) == ["Updates must be a JSON array."]


def test_workflow_categorizes_sample_updates_and_counts_tasks(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "workflow.sqlite"
    result = run_workflow(
        output_path=tmp_path / "daily-digest.json",
        database_path=database_path,
    )

    assert result["status"] == "completed"
    assert [stage["name"] for stage in result["stages"]] == [
        "Trigger",
        "Collect",
        "Validate",
        "Transform",
        "Make Decisions",
        "Generate Output",
        "Log Result",
    ]
    assert result["digest"]["summary"] == {
        "total_employees": 5,
        "completed_tasks": 4,
        "ongoing_tasks": 3,
        "blocked_tasks": 1,
    }

    categories = result["digest"]["categories"]
    assert categories["blocked_tasks"][0]["employee_name"] == "Casey Patel"
    assert categories["blockers"][0]["employee_name"] == "Casey Patel"
    assert categories["blockers"][0]["blocker"].startswith("Waiting for")
    history = get_workflow_history(database_path=database_path)
    persisted_events = get_processed_employee_events(
        result["execution_id"],
        database_path,
    )
    assert history[0]["status"] == "completed"
    assert history[0]["valid_event_count"] == 5
    assert len(persisted_events) == 5


def test_workflow_skips_duplicate_event_ids(tmp_path: Path) -> None:
    update = {
        "event_id": "evt-duplicate",
        "employee_name": "Sam Example",
        "completed_tasks": ["Finished a sample task"],
        "ongoing_tasks": [],
        "blockers": [],
        "status": "completed",
        "timestamp": "2026-12-12T09:00:00Z",
    }
    events_path = tmp_path / "events.json"
    events_path.write_text(json.dumps([update, update]), encoding="utf-8")

    result = run_workflow(
        events_path,
        output_path=tmp_path / "digest.json",
        database_path=tmp_path / "workflow.sqlite",
    )

    assert result["status"] == "completed_with_errors"
    assert len(result["valid_events"]) == 1
    assert len(result["invalid_events"]) == 1
    assert "Duplicate event_id: evt-duplicate." in result["invalid_events"][0]["errors"]
    assert result["digest"]["summary"]["completed_tasks"] == 1


def test_repeated_event_submission_is_not_processed_twice(
    tmp_path: Path,
) -> None:
    event = {
        "event_id": "evt-repeat",
        "employee_name": "Repeat Example",
        "completed_tasks": ["Complete one sample task"],
        "ongoing_tasks": [],
        "blockers": [],
        "status": "completed",
        "timestamp": "2026-12-12T09:00:00Z",
    }
    input_path = tmp_path / "events.json"
    database_path = tmp_path / "workflow.sqlite"
    input_path.write_text(json.dumps([event]), encoding="utf-8")

    first_result = run_workflow(
        input_path,
        tmp_path / "first-digest.json",
        database_path,
    )
    second_result = run_workflow(
        input_path,
        tmp_path / "second-digest.json",
        database_path,
    )

    assert len(first_result["valid_events"]) == 1
    assert second_result["valid_events"] == []
    assert second_result["invalid_events"][0]["errors"] == [
        "Duplicate event_id: evt-repeat."
    ]
    assert second_result["digest"]["summary"]["completed_tasks"] == 0
    assert len(
        get_processed_employee_events(first_result["execution_id"], database_path)
    ) == 1
    assert len(
        get_processed_employee_events(second_result["execution_id"], database_path)
    ) == 0
    assert len(get_workflow_history(database_path=database_path)) == 2


def test_workflow_continues_after_an_invalid_event(tmp_path: Path) -> None:
    valid_update = {
        "event_id": "evt-valid",
        "employee_name": "Sam Example",
        "completed_tasks": ["Finished a sample task"],
        "ongoing_tasks": [],
        "blockers": [],
        "status": "completed",
        "timestamp": "2026-12-12T09:00:00Z",
    }
    later_update = {
        **valid_update,
        "event_id": "evt-later",
        "employee_name": "Alex Example",
        "completed_tasks": ["Finished a second sample task"],
    }
    invalid_update = {**valid_update, "event_id": "evt-invalid"}
    del invalid_update["employee_name"]
    events_path = tmp_path / "events.json"
    events_path.write_text(
        json.dumps([valid_update, invalid_update, later_update]),
        encoding="utf-8",
    )

    result = run_workflow(
        events_path,
        output_path=tmp_path / "digest.json",
        database_path=tmp_path / "workflow.sqlite",
    )

    assert result["status"] == "completed_with_errors"
    assert [event["event_id"] for event in result["valid_events"]] == [
        "evt-valid",
        "evt-later",
    ]
    assert result["invalid_events"][0]["index"] == 1
    assert result["invalid_events"][0]["errors"] == [
        "Missing required field: employee_name."
    ]
    assert result["digest"]["summary"]["completed_tasks"] == 2
    persisted_events = get_processed_employee_events(
        result["execution_id"],
        tmp_path / "workflow.sqlite",
    )
    assert [event["event_id"] for event in persisted_events] == [
        "evt-valid",
        "evt-later",
    ]


def test_workflow_writes_readable_dynamic_digest_json(tmp_path: Path) -> None:
    output_path = tmp_path / "nested" / "daily-digest.json"

    result = run_workflow(
        output_path=output_path,
        database_path=tmp_path / "workflow.sqlite",
    )
    saved_digest = json.loads(output_path.read_text(encoding="utf-8"))

    assert saved_digest == result["daily_digest"]
    assert saved_digest["title"] == "DAILY STANDUP DIGEST"
    assert saved_digest["generation_date"] == date.today().isoformat()
    assert saved_digest["total_employees"] == 5
    assert saved_digest["completed_task_count"] == 4
    assert saved_digest["ongoing_task_count"] == 3
    assert saved_digest["blocked_task_count"] == 1
    assert any(
        "Avery Morgan completed Added request logging" in line
        for line in saved_digest["readable_digest"].splitlines()
    )
    assert saved_digest["identified_blockers"] == [
        {
            "employee_name": "Casey Patel",
            "blocker": "Waiting for the agreed event schema from the integration team",
        }
    ]
    assert "1 reported blocker needs attention." in saved_digest[
        "overall_team_progress_summary"
    ]
    assert saved_digest["recommended_attention_areas"] == [
        "Follow up with Casey Patel on: Waiting for the agreed event schema from the integration team"
    ]


def test_workflow_generates_empty_digest_without_inventing_updates(
    tmp_path: Path,
) -> None:
    events_path = tmp_path / "empty-events.json"
    output_path = tmp_path / "daily-digest.json"
    events_path.write_text("[]", encoding="utf-8")

    result = run_workflow(
        events_path,
        output_path=output_path,
        database_path=tmp_path / "workflow.sqlite",
    )
    digest = result["daily_digest"]

    assert result["status"] == "completed"
    assert digest["total_employees"] == 0
    assert digest["completed_task_count"] == 0
    assert digest["ongoing_task_count"] == 0
    assert digest["blocked_task_count"] == 0
    assert digest["employee_progress"] == []
    assert digest["identified_blockers"] == []
    assert digest["recommended_attention_areas"] == []
    assert "No employee updates were reported." in digest["readable_digest"]
    assert json.loads(output_path.read_text(encoding="utf-8")) == digest


def test_workflow_digest_with_no_blockers_recommends_no_attention(
    tmp_path: Path,
) -> None:
    event = {
        "event_id": "evt-no-blockers",
        "employee_name": "Clear Path",
        "completed_tasks": [],
        "ongoing_tasks": ["Finish the local API test"],
        "blockers": [],
        "status": "in_progress",
        "timestamp": "2026-12-12T09:00:00Z",
    }
    input_path = tmp_path / "events.json"
    input_path.write_text(json.dumps([event]), encoding="utf-8")

    result = run_workflow(
        input_path,
        tmp_path / "daily-digest.json",
        tmp_path / "workflow.sqlite",
    )

    assert result["daily_digest"]["identified_blockers"] == []
    assert result["daily_digest"]["recommended_attention_areas"] == []
    assert "No blockers were reported." in result["daily_digest"][
        "overall_team_progress_summary"
    ]


def test_workflow_logs_lifecycle_and_event_outcomes(tmp_path: Path) -> None:
    event = {
        "event_id": "evt-log-test",
        "employee_name": "Synthetic Example",
        "completed_tasks": ["Finished a test task"],
        "ongoing_tasks": [],
        "blockers": [],
        "status": "completed",
        "timestamp": "2026-12-12T09:00:00Z",
    }
    input_path = tmp_path / "events.json"
    input_path.write_text(
        json.dumps([event, event, {"event_id": "invalid"}]),
        encoding="utf-8",
    )
    log_path = tmp_path / "logs" / "execution.log"
    app_logger = configure_logging(log_path)
    log_handler = next(
        handler
        for handler in app_logger.handlers
        if getattr(handler, "_standup_log_path", None) == str(log_path.resolve())
    )

    try:
        result = run_workflow(
            input_path,
            tmp_path / "daily-digest.json",
            tmp_path / "workflow.sqlite",
        )
        log_handler.flush()
        contents = log_path.read_text(encoding="utf-8")
    finally:
        app_logger.removeHandler(log_handler)
        log_handler.close()

    assert result["status"] == "completed_with_errors"
    assert "Workflow started execution_id=" in contents
    assert "Employee event processed" in contents
    assert "Duplicate employee event rejected" in contents
    assert "Invalid employee event rejected" in contents
    assert "Digest generated execution_id=" in contents
    assert "status=completed_with_errors" in contents
