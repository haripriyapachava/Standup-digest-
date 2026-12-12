"""Local-only notification preview and delivery simulation."""

import copy
import json
import threading
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database import (
    get_mock_notification_record,
    save_mock_notification_record,
)
from app.logger import get_logger

MAX_ALLOWED_ATTEMPTS = 3
logger = get_logger("mock_notification")


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class MockNotificationService:
    """Record digest previews and simulate approved notification attempts only."""

    def __init__(
        self,
        max_attempts: int = MAX_ALLOWED_ATTEMPTS,
        database_path: str | Path | None = None,
    ) -> None:
        self._validate_attempt_limit(max_attempts)
        self.max_attempts = max_attempts
        self.database_path = database_path
        self._records: dict[str, dict[str, Any]] = {}
        self._attempt_history: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    @staticmethod
    def _validate_attempt_limit(attempt_limit: int) -> None:
        if (
            isinstance(attempt_limit, bool)
            or not isinstance(attempt_limit, int)
            or not 1 <= attempt_limit <= MAX_ALLOWED_ATTEMPTS
        ):
            raise ValueError(
                f"max_attempts must be between 1 and {MAX_ALLOWED_ATTEMPTS}."
            )

    def preview(self, digest: Mapping[str, Any]) -> dict[str, Any]:
        """Record a digest for simulated manager notification, pending approval."""
        if not isinstance(digest, Mapping):
            raise ValueError("digest must be a JSON object.")

        try:
            safe_digest = json.loads(json.dumps(digest, ensure_ascii=False))
        except (TypeError, ValueError) as error:
            raise ValueError("digest must contain only JSON-compatible values.") from error

        notification_id = uuid.uuid4().hex
        record = {
            "notification_id": notification_id,
            "recipient": "manager (simulated)",
            "status": "pending_approval",
            "approved": False,
            "approval_timestamp": None,
            "digest": safe_digest,
            "attempts": [],
            "final_failure_details": None,
            "created_at": _utc_timestamp(),
        }
        save_mock_notification_record(record, self.database_path)
        with self._lock:
            self._records[notification_id] = record
        logger.info("Created simulated notification preview %s.", notification_id)
        return copy.deepcopy(record)

    def approve(
        self,
        notification_id: str,
        *,
        approved: bool,
        max_attempts: int | None = None,
        simulated_failure_attempts: int = 0,
    ) -> dict[str, Any] | None:
        """Record an explicit decision, then simulate delivery if approved.

        ``simulated_failure_attempts`` controls how many initial attempts fail.
        No external notification action is ever performed.
        """
        attempt_limit = self.max_attempts if max_attempts is None else max_attempts
        self._validate_attempt_limit(attempt_limit)
        if (
            isinstance(simulated_failure_attempts, bool)
            or not isinstance(simulated_failure_attempts, int)
            or not 0 <= simulated_failure_attempts <= MAX_ALLOWED_ATTEMPTS
        ):
            raise ValueError(
                "simulated_failure_attempts must be between 0 and "
                f"{MAX_ALLOWED_ATTEMPTS}."
            )
        if not isinstance(approved, bool):
            raise ValueError("approved must be a boolean.")

        with self._lock:
            record = self._load_record(notification_id)
            if record is None:
                return None

            if record["status"] != "pending_approval":
                return copy.deepcopy(record)

            decision_timestamp = _utc_timestamp()
            record["approved"] = approved
            record["approval_timestamp"] = decision_timestamp
            logger.info(
                "Mock notification approval decision recorded "
                "notification_id=%s approved=%s.",
                notification_id,
                approved,
            )
            if not approved:
                record["status"] = "rejected"
                save_mock_notification_record(record, self.database_path)
                logger.info(
                    "Simulated notification %s was not approved.",
                    notification_id,
                )
                return copy.deepcopy(record)

            record["status"] = "approved"
            save_mock_notification_record(record, self.database_path)
            for attempt_number in range(1, attempt_limit + 1):
                failed = attempt_number <= simulated_failure_attempts
                attempt = {
                    "attempt_number": attempt_number,
                    "max_attempts": attempt_limit,
                    "result": (
                        "simulated_temporary_failure"
                        if failed
                        else "simulated_success"
                    ),
                    "success": not failed,
                    "timestamp": _utc_timestamp(),
                }
                record["attempts"].append(attempt)
                self._attempt_history.append(
                    {"notification_id": notification_id, **attempt}
                )

                if failed:
                    record["status"] = "retrying"
                    save_mock_notification_record(record, self.database_path)
                    logger.warning(
                        "Simulated notification %s attempt %d/%d failed temporarily.",
                        notification_id,
                        attempt_number,
                        attempt_limit,
                    )
                    continue

                record["status"] = "simulated_sent"
                save_mock_notification_record(record, self.database_path)
                logger.info(
                    "Simulated notification %s succeeded on attempt %d.",
                    notification_id,
                    attempt_number,
                )
                break
            else:
                record["status"] = "failed"
                record["final_failure_details"] = {
                    "code": "SIMULATED_RETRY_EXHAUSTED",
                    "message": (
                        "All "
                        f"{attempt_limit} simulated notification attempts failed."
                    ),
                    "attempts_made": attempt_limit,
                    "last_attempt_timestamp": record["attempts"][-1]["timestamp"],
                }
                logger.error(
                    "Simulated notification %s failed after %d attempts.",
                    notification_id,
                    attempt_limit,
                )
                save_mock_notification_record(record, self.database_path)

            return copy.deepcopy(record)

    def _load_record(self, notification_id: str) -> dict[str, Any] | None:
        record = self._records.get(notification_id)
        if record is not None:
            return record

        record = get_mock_notification_record(notification_id, self.database_path)
        if record is not None:
            self._records[notification_id] = record
            self._attempt_history.extend(
                {"notification_id": notification_id, **attempt}
                for attempt in record["attempts"]
            )
        return record

    def get_notification(self, notification_id: str) -> dict[str, Any] | None:
        """Return a copy of a notification record, if present."""
        with self._lock:
            record = self._load_record(notification_id)
            return copy.deepcopy(record) if record is not None else None

    def get_attempt_history(
        self,
        notification_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return recorded attempt outcomes, optionally for one notification."""
        with self._lock:
            attempts = self._attempt_history
            if notification_id is not None:
                attempts = [
                    attempt
                    for attempt in attempts
                    if attempt["notification_id"] == notification_id
                ]
            return copy.deepcopy(attempts)


mock_notification_service = MockNotificationService()
