"""API tests for the local standup workflow endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

TEST_API_KEY = "TEST_ONLY_STANDUP_API_KEY"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Use an isolated SQLite file for each API test."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "workflow-history.sqlite"))
    monkeypatch.setenv("API_KEY", TEST_API_KEY)
    return TestClient(app, headers={"X-API-Key": TEST_API_KEY})


def _valid_update() -> dict[str, object]:
    return {
        "event_id": "api-test-001",
        "employee_name": "Morgan Example",
        "completed_tasks": ["Reviewed the sample update"],
        "ongoing_tasks": ["Preparing a local test"],
        "blockers": [],
        "status": "in_progress",
        "timestamp": "2026-12-12T10:00:00Z",
    }


def test_health_endpoint_reports_running_status(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_routes_require_a_valid_api_key(client: TestClient) -> None:
    unauthenticated_client = TestClient(app)

    assert unauthenticated_client.get("/health").status_code == 401
    assert client.get(
        "/health",
        headers={"X-API-Key": "incorrect-test-key"},
    ).status_code == 401
    assert client.get("/health").status_code == 200


def test_api_fails_closed_when_api_key_is_not_configured(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("API_KEY")

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["detail"] == "API authentication is not configured."


def test_employee_updates_are_saved_and_included_in_the_next_digest(
    client: TestClient,
) -> None:
    initial = client.get("/employee-updates")
    assert initial.status_code == 200
    assert initial.json()["count"] == 5
    assert initial.json()["events"][0]["source"] == "sample"

    response = client.post(
        "/employee-updates",
        json={
            "employee_name": "Morgan Example",
            "completed_tasks": ["Completed a dashboard test"],
            "ongoing_tasks": ["Reviewing the local integration"],
            "blockers": [],
            "status": "in_progress",
        },
    )
    assert response.status_code == 201
    submitted = response.json()["event"]
    assert response.json()["status"] == "pending"
    assert submitted["employee_name"] == "Morgan Example"

    updates = client.get("/employee-updates").json()["events"]
    submitted_update = next(
        event for event in updates if event["event_id"] == submitted["event_id"]
    )
    assert submitted_update["processing_status"] == "pending"

    run_response = client.post("/workflow/run")
    assert run_response.status_code == 200
    assert run_response.json()["valid_event_count"] == 6
    assert run_response.json()["digest"]["total_employees"] == 6

    processed_update = next(
        event
        for event in client.get("/employee-updates").json()["events"]
        if event["event_id"] == submitted["event_id"]
    )
    assert processed_update["processing_status"] == "processed"


def test_employee_update_submission_rejects_empty_name(
    client: TestClient,
) -> None:
    response = client.post(
        "/employee-updates",
        json={
            "employee_name": "  ",
            "completed_tasks": [],
            "ongoing_tasks": [],
            "blockers": [],
            "status": "in_progress",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"]["status"] == "invalid"
    assert any(
        error.startswith("employee_name must be")
        for error in response.json()["detail"]["errors"]
    )


def test_frontend_origin_is_allowed_by_cors(client: TestClient) -> None:
    response = client.options(
        "/employee-updates",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-api-key",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "x-api-key" in response.headers["access-control-allow-headers"].lower()


def test_cors_origins_are_read_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.main import _get_cors_origins

    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://dashboard.example, https://preview.example/",
    )
    assert _get_cors_origins() == [
        "https://dashboard.example",
        "https://preview.example",
    ]

    monkeypatch.setenv("CORS_ORIGINS", "")
    assert _get_cors_origins() == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_workflow_logs_endpoint_returns_structured_recent_entries(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import main

    monkeypatch.setattr(
        main,
        "get_recent_log_entries",
        lambda limit: [
            {
                "timestamp": "2026-12-12T10:00:00Z",
                "level": "WARNING",
                "logger": "standup_digest.workflow",
                "message": "Invalid employee event rejected.",
            }
        ],
    )

    response = client.get("/workflow/logs?limit=20")

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["entries"][0]["level"] == "WARNING"


def test_workflow_test_validates_and_processes_update(
    client: TestClient,
) -> None:
    response = client.post("/workflow/test", json=_valid_update())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "valid"
    assert body["event_id"] == "api-test-001"
    assert body["processing_result"]["summary"] == {
        "total_employees": 1,
        "completed_tasks": 1,
        "ongoing_tasks": 1,
        "blocked_tasks": 0,
    }


def test_workflow_test_rejects_invalid_update(client: TestClient) -> None:
    invalid_update = {**_valid_update(), "status": "finished"}

    response = client.post("/workflow/test", json=invalid_update)

    assert response.status_code == 422
    assert response.json()["detail"]["status"] == "invalid"
    assert any(
        error.startswith("status must be one of:")
        for error in response.json()["detail"]["errors"]
    )


def test_workflow_test_rejects_missing_employee_name(
    client: TestClient,
) -> None:
    update = _valid_update()
    update.pop("employee_name")

    response = client.post("/workflow/test", json=update)

    assert response.status_code == 422
    assert response.json()["status"] == "invalid_request"
    assert "Morgan Example" not in response.text


def test_request_schema_errors_do_not_echo_submitted_values(
    client: TestClient,
) -> None:
    response = client.post(
        "/workflow/test",
        json={**_valid_update(), "employee_name": {"private": "do-not-echo"}},
    )

    assert response.status_code == 422
    assert "do-not-echo" not in response.text


def test_run_history_and_latest_endpoints(client: TestClient) -> None:
    assert client.get("/workflow/history").json() == {
        "count": 0,
        "records": [],
    }
    assert client.get("/workflow/latest").status_code == 404

    run_response = client.post("/workflow/run")

    assert run_response.status_code == 200
    run_body = run_response.json()
    assert run_body["status"] == "completed"
    assert run_body["digest"]["title"] == "DAILY STANDUP DIGEST"
    assert run_body["valid_event_count"] >= 5

    history_response = client.get("/workflow/history")
    assert history_response.status_code == 200
    history = history_response.json()
    assert history["count"] == 1
    assert history["records"][0]["digest"] == run_body["digest"]

    latest_response = client.get("/workflow/latest")
    assert latest_response.status_code == 200
    assert latest_response.json()["digest"] == run_body["digest"]


def test_notification_preview_requires_explicit_approval(
    client: TestClient,
) -> None:
    assert client.post("/notification/preview").status_code == 404
    assert client.post("/workflow/run").status_code == 200

    preview_response = client.post("/notification/preview")
    assert preview_response.status_code == 201
    preview = preview_response.json()
    assert preview["status"] == "pending_approval"
    assert preview["approved"] is False
    assert preview["attempts"] == []

    missing_approval = client.post(
        "/notification/approve",
        json={"notification_id": preview["notification_id"]},
    )
    assert missing_approval.status_code == 422
    still_pending = client.post("/notification/preview")
    assert still_pending.status_code == 201
    assert still_pending.json()["approved"] is False

    approval_response = client.post(
        "/notification/approve",
        json={
            "notification_id": preview["notification_id"],
            "approved": True,
            "max_attempts": 2,
            "simulated_failure_attempts": 1,
        },
    )
    assert approval_response.status_code == 200
    approval = approval_response.json()
    assert approval["status"] == "simulated_sent"
    assert approval["approved"] is True
    assert len(approval["attempts"]) == 2
    assert approval["attempts"][0]["success"] is False
    assert approval["attempts"][1]["success"] is True


def test_notification_rejection_never_attempts_delivery(
    client: TestClient,
) -> None:
    client.post("/workflow/run")
    preview = client.post("/notification/preview").json()

    response = client.post(
        "/notification/approve",
        json={
            "notification_id": preview["notification_id"],
            "approved": False,
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["approved"] is False
    assert response.json()["attempts"] == []


def test_database_failure_returns_safe_api_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_path = tmp_path / "not-a-database"
    database_path.mkdir()
    monkeypatch.setenv("DATABASE_PATH", str(database_path))
    monkeypatch.setenv("API_KEY", TEST_API_KEY)

    response = TestClient(
        app,
        headers={"X-API-Key": TEST_API_KEY},
    ).get("/workflow/history")

    assert response.status_code == 503
    assert response.json()["detail"]["status"] == "error"
    assert str(database_path) not in response.text
