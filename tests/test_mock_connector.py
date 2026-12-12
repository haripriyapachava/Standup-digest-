"""Tests for local notification preview and retry simulation."""

from pathlib import Path

import pytest

from app.logger import configure_logging
from app.mock_connector import MockNotificationService


@pytest.fixture
def service(tmp_path: Path) -> MockNotificationService:
    return MockNotificationService(database_path=tmp_path / "notifications.sqlite")


def test_notification_is_pending_until_explicit_approval(
    service: MockNotificationService,
) -> None:
    preview = service.preview({"title": "Synthetic digest"})

    assert preview["status"] == "pending_approval"
    assert preview["approved"] is False
    assert preview["attempts"] == []
    assert service.get_attempt_history(preview["notification_id"]) == []

    result = service.approve(
        preview["notification_id"],
        approved=True,
        simulated_failure_attempts=1,
    )

    assert result is not None
    assert result["approved"] is True
    assert result["status"] == "simulated_sent"
    assert [attempt["success"] for attempt in result["attempts"]] == [False, True]
    assert len(service.get_attempt_history(preview["notification_id"])) == 2
    restarted_service = MockNotificationService(
        database_path=service.database_path
    )
    assert restarted_service.get_notification(preview["notification_id"]) == result


def test_notification_retries_stop_at_configured_limit_and_log_failure(
    tmp_path: Path,
    service: MockNotificationService,
) -> None:
    log_path = tmp_path / "logs" / "execution.log"
    app_logger = configure_logging(log_path)
    custom_handler = next(
        handler
        for handler in app_logger.handlers
        if getattr(handler, "_standup_log_path", None) == str(log_path.resolve())
    )
    preview = service.preview({"title": "Synthetic digest"})

    try:
        result = service.approve(
            preview["notification_id"],
            approved=True,
            max_attempts=3,
            simulated_failure_attempts=3,
        )
        custom_handler.flush()
        contents = log_path.read_text(encoding="utf-8")
    finally:
        app_logger.removeHandler(custom_handler)
        custom_handler.close()

    assert result is not None
    assert result["status"] == "failed"
    assert len(result["attempts"]) == 3
    assert len(service.get_attempt_history(preview["notification_id"])) == 3
    assert result["final_failure_details"] == {
        "code": "SIMULATED_RETRY_EXHAUSTED",
        "message": "All 3 simulated notification attempts failed.",
        "attempts_made": 3,
        "last_attempt_timestamp": result["attempts"][-1]["timestamp"],
    }
    assert "attempt 3/3 failed temporarily" in contents
    assert "failed after 3 attempts" in contents

    next_preview = service.preview({"title": "Recovery check"})
    recovered = service.approve(
        next_preview["notification_id"],
        approved=True,
    )
    assert recovered is not None
    assert recovered["status"] == "simulated_sent"
    assert len(recovered["attempts"]) == 1


def test_rejection_does_not_attempt_notification(
    service: MockNotificationService,
) -> None:
    preview = service.preview({"title": "Synthetic digest"})

    result = service.approve(preview["notification_id"], approved=False)

    assert result is not None
    assert result["status"] == "rejected"
    assert result["approved"] is False
    assert result["attempts"] == []
    assert service.get_attempt_history(preview["notification_id"]) == []

    repeated_decision = service.approve(
        preview["notification_id"],
        approved=True,
    )
    assert repeated_decision == result
    assert service.get_attempt_history(preview["notification_id"]) == []


def test_attempt_limit_cannot_exceed_three(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="between 1 and 3"):
        MockNotificationService(
            max_attempts=4,
            database_path=tmp_path / "notifications.sqlite",
        )
