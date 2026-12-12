"""Coordinate collection, validation, processing, and reporting of updates."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from app.database import (
    complete_workflow_execution,
    get_pending_employee_updates,
    get_submitted_employee_updates,
    get_processed_employee_events,
    mark_employee_updates_processed,
    save_processed_events,
    start_workflow_execution,
)
from app.logger import get_logger
from app.processor import process_updates
from app.summarizer import DEFAULT_OUTPUT_PATH, generate_digest
from app.validator import validate_update

DEFAULT_EVENTS_PATH = (
    Path(__file__).resolve().parents[1] / "sample-data" / "test-events.json"
)
logger = get_logger("workflow")


def run_workflow(
    input_path: str | Path = DEFAULT_EVENTS_PATH,
    output_path: str | Path = DEFAULT_OUTPUT_PATH,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run the local standup digest workflow and return its execution result.

    Individual invalid events are recorded and skipped while later events are
    still processed. A missing or unreadable input file returns a failed result.
    """
    pending_employee_updates = get_pending_employee_updates(database_path)
    execution_id = start_workflow_execution(database_path)
    stages: list[dict[str, str]] = [
        {"name": "Trigger", "status": "completed"},
    ]
    path = Path(input_path)
    logger.info("Workflow started execution_id=%d.", execution_id)

    try:
        collected_events = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        stages.append({"name": "Collect", "status": "failed"})
        complete_workflow_execution(
            execution_id,
            status="failed",
            valid_event_count=0,
            invalid_event_count=0,
            failure_details={"code": "collection_failed"},
            database_path=database_path,
        )
        logger.error("Workflow collection failed execution_id=%d.", execution_id)
        logger.info("Workflow completed execution_id=%d status=failed.", execution_id)
        return {
            "execution_id": execution_id,
            "status": "failed",
            "stages": stages,
            "valid_events": [],
            "invalid_events": [],
            "digest": None,
            "error": "Could not collect standup events from the local JSON file.",
        }

    if isinstance(collected_events, list):
        collected_events.extend(pending_employee_updates)

    stages.append({"name": "Collect", "status": "completed"})
    valid_events: list[dict[str, Any]] = []
    valid_event_indices: list[int] = []
    invalid_events: list[dict[str, Any]] = []
    seen_event_ids: set[str] = set()

    if not isinstance(collected_events, list):
        invalid_events.append(
            {
                "index": None,
                "event": collected_events,
                "errors": ["Updates must be a JSON array."],
            }
        )
        logger.warning(
            "Invalid event collection rejected execution_id=%d.",
            execution_id,
        )
    else:
        for index, event in enumerate(collected_events):
            errors = validate_update(event, seen_event_ids)
            if isinstance(event, Mapping):
                event_id = event.get("event_id")
                if isinstance(event_id, str) and event_id.strip():
                    seen_event_ids.add(event_id)

            if errors:
                invalid_events.append(
                    {"index": index, "event": event, "errors": errors}
                )
                if any("Duplicate event_id:" in error for error in errors):
                    logger.warning(
                        "Duplicate employee event rejected execution_id=%d "
                        "event_index=%d.",
                        execution_id,
                        index,
                    )
                else:
                    logger.warning(
                        "Invalid employee event rejected execution_id=%d "
                        "event_index=%d.",
                        execution_id,
                        index,
                    )
            else:
                valid_events.append(dict(event))
                valid_event_indices.append(index)

    stages.append({"name": "Validate", "status": "completed"})
    candidate_events = valid_events
    save_processed_events(execution_id, candidate_events, database_path)
    persisted_event_ids = {
        event["event_id"]
        for event in get_processed_employee_events(execution_id, database_path)
    }
    valid_events = []
    for index, event in zip(valid_event_indices, candidate_events):
        if event["event_id"] in persisted_event_ids:
            valid_events.append(event)
            logger.info(
                "Employee event processed execution_id=%d event_index=%d.",
                execution_id,
                index,
            )
            continue

        invalid_events.append(
            {
                "index": index,
                "event": event,
                "errors": [f"Duplicate event_id: {event['event_id']}."],
            }
        )
        logger.warning(
            "Previously processed employee event rejected "
            "execution_id=%d event_index=%d.",
            execution_id,
            index,
        )

    processed = process_updates(valid_events)
    stages.append({"name": "Transform", "status": "completed"})

    execution_status = (
        "completed_with_errors" if invalid_events else "completed"
    )
    stages.append({"name": "Make Decisions", "status": "completed"})
    processed_digest = {
        "summary": processed["summary"],
        "categories": processed["categories"],
    }
    result = {
        "execution_id": execution_id,
        "status": execution_status,
        "stages": stages,
        "valid_events": valid_events,
        "invalid_events": invalid_events,
        "digest": processed_digest,
    }
    result["daily_digest"] = generate_digest(result, output_path=output_path)
    logger.info("Digest generated execution_id=%d.", execution_id)
    stages.append({"name": "Generate Output", "status": "completed"})

    stages.append({"name": "Log Result", "status": "completed"})
    complete_workflow_execution(
        execution_id,
        status=execution_status,
        valid_event_count=len(valid_events),
        invalid_event_count=len(invalid_events),
        digest=result["daily_digest"],
        database_path=database_path,
    )
    mark_employee_updates_processed(
        [event["event_id"] for event in pending_employee_updates],
        database_path,
    )
    logger.info(
        "Workflow completed execution_id=%d status=%s valid_events=%d "
        "invalid_events=%d.",
        execution_id,
        execution_status,
        len(valid_events),
        len(invalid_events),
    )
    return result


def get_employee_updates(
    limit: int = 100,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return sample updates and persisted submissions for the UI."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200.")

    sample_updates = json.loads(DEFAULT_EVENTS_PATH.read_text(encoding="utf-8"))
    if not isinstance(sample_updates, list):
        raise ValueError("Sample employee updates must be a JSON array.")

    submitted_updates = get_submitted_employee_updates(limit, database_path)
    sample_records = [
        {
            **event,
            "source": "sample",
            "processing_status": "sample",
            "submitted_at": None,
            "processed_at": None,
        }
        for event in sample_updates
    ]
    events = (submitted_updates + sample_records)[:limit]
    return {"count": len(events), "events": events}
