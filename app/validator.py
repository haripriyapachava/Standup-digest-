"""Validate the shape and required fields of standup update events."""

from collections.abc import Collection, Mapping
from datetime import datetime

SUPPORTED_STATUSES = frozenset({"completed", "in_progress", "blocked"})
TASK_FIELDS = ("completed_tasks", "ongoing_tasks", "blockers")
REQUIRED_FIELDS = ("event_id", "employee_name", *TASK_FIELDS, "status", "timestamp")


def validate_update(
    update: object,
    seen_event_ids: Collection[str] = (),
) -> list[str]:
    """Return validation errors for one employee update.

    ``seen_event_ids`` lets callers check uniqueness while validating a batch.
    Malformed input is reported as errors rather than raising exceptions.
    """
    if not isinstance(update, Mapping):
        return ["Update must be a JSON object."]

    errors: list[str] = []
    for field in REQUIRED_FIELDS:
        if field not in update:
            errors.append(f"Missing required field: {field}.")

    event_id = update.get("event_id")
    if "event_id" in update:
        if not isinstance(event_id, str) or not event_id.strip():
            errors.append("event_id must be a non-empty string.")
        elif event_id in seen_event_ids:
            errors.append(f"Duplicate event_id: {event_id}.")

    employee_name = update.get("employee_name")
    if "employee_name" in update and (
        not isinstance(employee_name, str) or not employee_name.strip()
    ):
        errors.append("employee_name must be a non-empty string.")

    for field in TASK_FIELDS:
        if field not in update:
            continue
        value = update[field]
        if not isinstance(value, list) or any(
            not isinstance(task, str) or not task.strip() for task in value
        ):
            errors.append(f"{field} must be a list of non-empty strings.")

    status = update.get("status")
    if "status" in update and (
        not isinstance(status, str) or status not in SUPPORTED_STATUSES
    ):
        allowed = ", ".join(sorted(SUPPORTED_STATUSES))
        errors.append(f"status must be one of: {allowed}.")

    timestamp = update.get("timestamp")
    if "timestamp" in update:
        if not isinstance(timestamp, str) or not timestamp.strip():
            errors.append("timestamp must be a valid ISO 8601 date-time string.")
        else:
            try:
                datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            except ValueError:
                errors.append("timestamp must be a valid ISO 8601 date-time string.")

    return errors


def validate_updates(updates: object) -> list[str]:
    """Return validation errors for a list of updates, including duplicate IDs."""
    if not isinstance(updates, list):
        return ["Updates must be a JSON array."]

    errors: list[str] = []
    seen_event_ids: set[str] = set()
    for index, update in enumerate(updates):
        update_errors = validate_update(update, seen_event_ids)
        errors.extend(f"Update {index}: {error}" for error in update_errors)

        if isinstance(update, Mapping):
            event_id = update.get("event_id")
            if isinstance(event_id, str) and event_id.strip():
                seen_event_ids.add(event_id)

    return errors
