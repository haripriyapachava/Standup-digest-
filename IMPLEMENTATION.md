# Implementation Notes

## Scope and safety

This prototype processes synthetic standup data locally. It uses no paid API,
external AI service, email provider, or messaging system. The optional
notification service writes a local preview and attempt history to SQLite;
it never performs an outbound action. API requests and examples should use
fictional employee details only.

## Workflow implementation

### 1. Trigger

The workflow can be started directly with `run_workflow()` or through
`POST /workflow/run`, which is called by the Daily Digest page's Generate
Digest button. The trigger creates a SQLite workflow execution with status
`running` and records a UTC start timestamp. The API route returns the
generated digest and counts of accepted and rejected events.

### 2. Input collection and validation

The workflow reads `sample-data/test-events.json` as a JSON array. For each
event, `validate_update()` checks that:

- all required fields are present;
- `event_id` and `employee_name` are non-empty strings;
- `completed_tasks`, `ongoing_tasks`, and `blockers` are lists of non-empty
  strings;
- `status` is `completed`, `in_progress`, or `blocked`; and
- `timestamp` is parseable as an ISO 8601 date-time.

The Employee Updates page posts to `POST /employee-updates`. The API validates
the submitted synthetic fields, assigns an event ID and UTC timestamp, and
saves the update in the `submitted_employee_updates` SQLite table. These
queued updates are included in the next workflow collection step. `GET
/employee-updates` combines the bundled samples with persisted submissions for
the UI table.

The workflow also checks IDs against earlier records in SQLite. Duplicate,
missing, and malformed events are placed in `invalid_events`, logged by index
and outcome, and not passed to task processing. Invalid input does not abort
the other updates.

### 3. Data transformation

`process_updates()` creates task-level records with their event and employee
association:

- tasks in `completed_tasks` become completed task records;
- `ongoing_tasks` become ongoing records unless the update status is `blocked`;
- ongoing tasks for a blocked update become blocked task records; and
- each supplied blocker is associated with its reporting employee.

Counts are based on accepted events and individual tasks. The workflow stores
each accepted event once in `processed_employee_events`; a separate
`processed_event_ids` registry prevents an event from being processed again in
later executions using the same database.

### 4. Decisions and execution status

The workflow continues after event-level validation failures:

- `completed`: the input was processed without invalid events;
- `completed_with_errors`: valid events were processed, but one or more events
  were rejected; or
- `failed`: collection could not proceed, for example because the local JSON
  input could not be read.

Only valid, not-previously-processed updates contribute to task categories and
the digest. Invalid-event counts and execution status are retained in the
workflow history.

### 5. Blocker summarization

`summarizer.py` builds employee-wise progress from the accepted updates and
blocker details from the processor output. Attention recommendations are
generated only from reported blockers and identify the employee who reported
each blocker. No task progress or blocker is inferred. The structured digest
is written to `outputs/daily-digest.json` and stored in
`generated_daily_digests`.

### 6. Execution logging and persistence

`database.py` stores:

- workflow executions, start/completion times, status, counts, and failure
  codes;
- accepted employee event fields, with duplicate protection;
- generated digest JSON;
- mock notification approval state; and
- each mock notification attempt and outcome.

Database changes use parameterized SQL for values. Schema setup is additive so
existing execution history is retained. The application does not delete
history during normal execution.

`logger.py` writes UTC timestamps and application events to
`logs/execution.log`. Workflow start/completion, execution status, accepted,
invalid and duplicate events, digest generation, approval decisions, and
notification retries are logged. The formatter redacts common key/value
patterns for API keys, passwords, tokens, and secrets. Logs avoid raw employee
event payloads and validation values; secret redaction is defense-in-depth,
not a reason to submit secrets.

The Error Logs page reads recent entries through `GET /workflow/logs`; the API
returns parsed, redacted log messages rather than exposing the log file path.
The dashboard and other pages use the browser Fetch client, which sends the
configured `X-API-Key` header to every API endpoint. The backend compares it
with `API_KEY` from its process environment and rejects missing or incorrect
keys; if the backend key is unset, it fails closed with a service-unavailable
response. CORS origins come from the comma-separated `CORS_ORIGINS` environment
variable, falling back to the two local Vite origins on port 5173.

### 7. Retry and simulated recovery

`MockNotificationService` defaults to three attempts and rejects limits outside
1-3. API callers may choose a lower limit. `simulated_failure_attempts`
specifies how many initial attempts should fail temporarily; the next attempt
succeeds if one remains. Every attempt is recorded in memory, SQLite, and the
application log. If all allowed attempts fail, the service records
`SIMULATED_RETRY_EXHAUSTED` and final failure details, then stops. A later
notification preview can be approved and simulated independently to demonstrate
recovery.

These are deterministic local outcomes. The implementation makes no real
network, email, or messaging call.

### 8. Human approval

`POST /notification/preview` copies the latest generated digest into a local
record with status `pending_approval` and `approved: false`. Previewing alone
does not start attempts.

`POST /notification/approve` requires both a `notification_id` and an explicit
boolean `approved` decision. Rejection marks the record `rejected` and records
no attempts. Approval records the decision first, then starts the mock retry
loop. Approval status and outcomes are persisted in
`mock_notification_approvals` and `mock_notification_attempts`.

The Daily Digest page first asks `POST /notification/preview` to create the
pending record. Only the Approve simulation or Reject button sends an
approval decision. Previewing never starts attempts, and all delivery
outcomes remain local simulations.

## Frontend behavior

The Vite application is in `frontend/`. `src/api.js` sends Fetch requests to
`VITE_API_BASE_URL` (default `http://127.0.0.1:8000`) and attaches the
`VITE_API_KEY` value as `X-API-Key`. Since Vite embeds `VITE_` variables in
the public bundle, this shared key is visible to frontend visitors and should
not be treated as production-grade authentication. The client surfaces backend
errors as readable messages. Dashboard metrics come from the latest persisted
digest; updates, execution history, and logs come from their corresponding
backend endpoints. An empty database is represented as an empty state rather
than fabricated sample statistics. The Daily Digest page displays the
workflow response and downloads that JSON locally.

The frontend uses React, Vite, Tailwind CSS, and a local simulation only.
`npm run lint` checks the JavaScript/JSX source and `npm run build` creates
the production bundle in `frontend/dist/`.

## Mandatory test scenario verification

Run all tests with:

```powershell
python -m pytest -q
```

The current test suite verifies:

1. **Normal event:** `test_workflow_categorizes_sample_updates_and_counts_tasks`,
   `test_workflow_writes_readable_dynamic_digest_json`, and
   `test_run_history_and_latest_endpoints` cover valid sample updates,
   categorization, digest output, and persisted workflow history.
2. **Invalid event:** `test_workflow_continues_after_an_invalid_event` and
   `test_workflow_test_rejects_missing_employee_name` verify rejection,
   exclusion from valid events, and continued processing.
   `test_workflow_logs_lifecycle_and_event_outcomes` verifies invalid and
   duplicate outcomes are logged.
3. **Simulated failure:** `test_notification_retries_stop_at_configured_limit_and_log_failure`
   verifies bounded attempts, final failure details, logging, and recovery.
   `test_notification_preview_requires_explicit_approval` verifies the
   separate preview and approval requirement.

Additional tests cover empty input, no blockers, multiple employees, duplicate
IDs across separate executions, SQLite migration and error handling, secret
redaction, and API error responses. All notification tests use the local
simulator.
