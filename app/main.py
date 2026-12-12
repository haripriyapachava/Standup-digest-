"""FastAPI application entry point and local workflow API."""

import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from app.database import (
    get_latest_digest,
    save_submitted_employee_update,
    get_workflow_history,
)
from app.logger import get_logger, get_recent_log_entries
from app.mock_connector import mock_notification_service
from app.processor import process_updates
from app.validator import validate_update
from app.workflow import get_employee_updates, run_workflow

logger = get_logger("api")

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _get_cors_origins() -> list[str]:
    """Read comma-separated browser origins, with local development defaults."""
    configured_origins = os.getenv("CORS_ORIGINS", "")
    if not configured_origins.strip():
        return DEFAULT_CORS_ORIGINS
    return [
        origin.strip().rstrip("/")
        for origin in configured_origins.split(",")
        if origin.strip()
    ]


def require_api_key(api_key: str | None = Depends(api_key_header)) -> None:
    """Reject API requests unless the configured shared key matches."""
    expected_api_key = os.getenv("API_KEY")
    if not expected_api_key:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured.",
        )
    if api_key is None or not secrets.compare_digest(
        api_key.encode("utf-8"),
        expected_api_key.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=401,
            detail="A valid API key is required.",
        )


app = FastAPI(
    title="Daily Standup Digest Automation",
    description="A local API for processing synthetic daily standup updates.",
    version="0.1.0",
    dependencies=[Depends(require_api_key)],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


class EmployeeUpdateRequest(BaseModel):
    """Request schema for validating one synthetic employee update."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(..., description="Unique identifier for this update.")
    employee_name: str = Field(..., description="Synthetic employee name.")
    completed_tasks: list[str] = Field(..., description="Tasks completed today.")
    ongoing_tasks: list[str] = Field(..., description="Tasks currently in progress.")
    blockers: list[str] = Field(..., description="Reported blockers, if any.")
    status: str = Field(..., description="completed, in_progress, or blocked.")
    timestamp: str = Field(..., description="ISO 8601 update timestamp.")


class NotificationApprovalRequest(BaseModel):
    """Explicit approval and test-only retry controls for a mock notification."""

    model_config = ConfigDict(extra="forbid")

    notification_id: str = Field(..., min_length=1)
    approved: bool = Field(
        ..., strict=True, description="Human approval decision."
    )
    max_attempts: int = Field(default=3, ge=1, le=3, strict=True)
    simulated_failure_attempts: int = Field(
        default=0, ge=0, le=3, strict=True
    )


class EmployeeUpdateSubmission(BaseModel):
    """Form fields for a new synthetic employee update."""

    model_config = ConfigDict(extra="forbid")

    employee_name: str
    completed_tasks: list[str] = Field(default_factory=list)
    ongoing_tasks: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    status: str


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    request: Request,
    error: RequestValidationError,
) -> JSONResponse:
    """Return a structured response without echoing submitted request values."""
    del request, error
    return JSONResponse(
        status_code=422,
        content={
            "status": "invalid_request",
            "message": "Request parameters or body did not match the endpoint schema.",
        },
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(
    request: Request,
    error: Exception,
) -> JSONResponse:
    """Log unexpected failures and avoid returning internal details to clients."""
    logger.error(
        "Unhandled API error on %s.",
        request.url.path,
        exc_info=(type(error), error, error.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={"status": "error", "message": "An internal error occurred."},
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok"}


@app.get("/employee-updates")
def employee_updates(
    limit: int = Query(default=100, ge=1, le=200),
) -> dict[str, Any]:
    """Return sample updates and updates submitted through the local UI."""
    try:
        return get_employee_updates(limit=limit)
    except (OSError, sqlite3.Error, ValueError):
        logger.exception("Could not read employee updates.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "Employee updates are temporarily unavailable.",
            },
        ) from None


@app.post("/employee-updates", status_code=201)
def submit_employee_update(
    payload: EmployeeUpdateSubmission,
) -> dict[str, Any]:
    """Validate and persist a synthetic update for the next workflow run."""
    update = payload.model_dump()
    update["event_id"] = uuid.uuid4().hex
    update["timestamp"] = datetime.now(timezone.utc).isoformat()
    errors = validate_update(update)
    if errors:
        raise HTTPException(
            status_code=422,
            detail={"status": "invalid", "errors": errors},
        )

    try:
        saved = save_submitted_employee_update(update)
    except (OSError, sqlite3.Error):
        logger.exception("Could not persist submitted employee update.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "Employee update could not be saved.",
            },
        ) from None
    if not saved:
        raise HTTPException(
            status_code=409,
            detail={
                "status": "duplicate",
                "message": "This employee update has already been submitted.",
            },
        )

    logger.info("Employee update submitted event_id=%s.", update["event_id"])
    return {"status": "pending", "event": update}


@app.post("/workflow/run")
def trigger_workflow() -> dict[str, Any]:
    """Run the local sample-data workflow and return its generated digest."""
    try:
        result = run_workflow()
    except (OSError, sqlite3.Error):
        logger.exception("Could not persist workflow execution.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "Workflow execution is temporarily unavailable.",
            },
        ) from None

    if result["status"] == "failed":
        raise HTTPException(
            status_code=500,
            detail={
                "status": "failed",
                "message": "The standup workflow could not be completed.",
            },
        )

    return {
        "status": result["status"],
        "valid_event_count": len(result["valid_events"]),
        "invalid_event_count": len(result["invalid_events"]),
        "digest": result["daily_digest"],
    }


@app.post("/workflow/test")
def test_update(payload: EmployeeUpdateRequest) -> dict[str, Any]:
    """Validate and process one supplied synthetic employee update."""
    update = payload.model_dump()
    errors = validate_update(update)
    if errors:
        raise HTTPException(
            status_code=422,
            detail={"status": "invalid", "errors": errors},
        )

    return {
        "status": "valid",
        "event_id": update["event_id"],
        "processing_result": process_updates([update]),
    }


@app.get("/workflow/history")
def workflow_history(
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """Return recent workflow execution records, excluding raw input events."""
    try:
        records = get_workflow_history(limit=limit)
    except (OSError, sqlite3.Error, ValueError):
        logger.exception("Could not read workflow execution history.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "Workflow execution history is unavailable.",
            },
        ) from None
    return {"count": len(records), "records": records}


@app.get("/workflow/logs")
def workflow_logs(
    limit: int = Query(default=100, ge=1, le=200),
) -> dict[str, Any]:
    """Return recent redacted application log entries for the local UI."""
    try:
        entries = get_recent_log_entries(limit=limit)
    except (OSError, ValueError):
        logger.exception("Could not read application log entries.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "Application logs are temporarily unavailable.",
            },
        ) from None
    return {"count": len(entries), "entries": entries}


@app.get("/workflow/latest")
def latest_digest() -> dict[str, Any]:
    """Return the latest generated digest or a structured not-found response."""
    try:
        digest = get_latest_digest()
    except (OSError, sqlite3.Error, ValueError):
        logger.exception("Could not read the latest workflow digest.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "Workflow execution history is unavailable.",
            },
        ) from None

    if digest is None:
        raise HTTPException(
            status_code=404,
            detail={
                "status": "not_found",
                "message": "No generated digest is available.",
            },
        )
    return {"digest": digest}


@app.post("/notification/preview", status_code=201)
def preview_notification() -> dict[str, Any]:
    """Create a pending preview of the latest digest; this does not approve it."""
    try:
        digest = get_latest_digest()
    except (OSError, sqlite3.Error, ValueError):
        logger.exception("Could not load a digest for notification preview.")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "error",
                "message": "A notification preview is unavailable.",
            },
        ) from None

    if digest is None:
        raise HTTPException(
            status_code=404,
            detail={
                "status": "not_found",
                "message": "Run the workflow before previewing a notification.",
            },
        )
    return mock_notification_service.preview(digest)


@app.post("/notification/approve")
def approve_notification(
    payload: NotificationApprovalRequest,
) -> dict[str, Any]:
    """Record an explicit decision and simulate retries only when approved."""
    try:
        record = mock_notification_service.approve(
            payload.notification_id,
            approved=payload.approved,
            max_attempts=payload.max_attempts,
            simulated_failure_attempts=payload.simulated_failure_attempts,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail={"status": "invalid", "message": str(error)},
        ) from None

    if record is None:
        raise HTTPException(
            status_code=404,
            detail={
                "status": "not_found",
                "message": "Notification preview was not found.",
            },
        )
    return record
