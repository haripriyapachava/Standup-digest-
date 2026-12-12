# Standup-digest-
An automated standup digest application built for Creare Mind that tracks employee updates, monitors completed, ongoing, and blocked tasks, and generates daily team summaries with execution history and error logging.

## Daily Standup Digest Automation

## Problem statement

Teams often collect daily progress updates manually. This makes it harder to
review completed work, understand what is still in progress, and identify
blockers consistently.

## Project objective

This internship prototype processes synthetic employee updates from a local
JSON file or a local API request. It validates updates, avoids reprocessing
event IDs, categorizes work, identifies reported blockers, generates a
readable digest, and records workflow history. It does not connect to real
company systems or send real notifications.

## Technology stack

- Python 3.10+
- FastAPI and Uvicorn for the local API
- SQLite (`sqlite3`) for local persistence
- JSON for sample input and digest output
- Pytest and FastAPI's test client for automated tests
- Pydantic for API request schemas
- React and Vite for the local web dashboard
- Tailwind CSS for responsive styling
- Fetch API for browser-to-backend requests

No paid APIs or external AI services are used. SQLite and JSON support come
from Python's standard library.

## Architecture and workflow

The workflow is divided into small modules and follows these stages:

`Trigger → Collect → Validate → Transform → Make Decisions → Generate Output → Log Result`

1. A local API request or a direct `run_workflow()` call triggers execution.
2. The workflow loads synthetic events from `sample-data/test-events.json`.
3. Each event is checked for required fields, supported status, timestamp
   format, and duplicate `event_id`.
4. Valid updates are categorized as completed, ongoing, or blocked tasks.
5. The workflow records a clear execution status and summarizes only reported
   work and blockers.
6. The digest is written to `outputs/daily-digest.json`; execution, event,
   digest, and mock-notification records are stored in SQLite.
7. UTC application logs are written to `logs/execution.log`.

The optional notification flow creates a pending digest preview. A separate,
explicit approval request is required before simulated attempts run. No
network, email, or messaging action is performed.

## Project structure

```text
.
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── validator.py
│   ├── processor.py
│   ├── summarizer.py
│   ├── workflow.py
│   ├── mock_connector.py
│   ├── logger.py
│   └── database.py
├── sample-data/
│   └── test-events.json
├── outputs/
│   ├── .gitkeep
│   ├── daily-digest.json       # generated locally; ignored by Git
│   └── standup_digest.db       # generated locally; ignored by Git
├── logs/
│   ├── .gitkeep
│   └── execution.log           # generated locally; ignored by Git
├── tests/
│   ├── test_api.py
│   ├── test_database.py
│   ├── test_logger.py
│   ├── test_mock_connector.py
│   └── test_workflow.py
├── frontend/
│   ├── public/
│   │   └── favicon.svg
│   ├── src/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   ├── index.css
│   │   └── main.jsx
│   ├── .env.example
│   ├── .gitignore
│   ├── eslint.config.js
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   └── vite.config.js
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── IMPLEMENTATION.md
```

Generated database, digest, and log files are local runtime data and are
excluded by `.gitignore`. The workspace's local `.vscode` settings and
`.github/modernize/.runtime` extension metadata are also excluded.
The frontend's `node_modules`, Vite cache, and production build output are
excluded as well.

## Installation

From the project root in PowerShell, create a virtual environment and install
the declared dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The database defaults to `outputs/standup_digest.db`. To override it for the
current PowerShell session, set `DATABASE_PATH`, for example:

```powershell
$env:DATABASE_PATH = ".\outputs\standup_digest.db"
```

`.env.example` is a safe template; the application does not automatically load
`.env` files. Set the following in the backend process before starting it:

```powershell
$env:API_KEY = "replace-with-a-long-random-api-key"
$env:CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
```

Every API endpoint requires the `X-API-Key` header. The API returns `503` if
`API_KEY` is not configured and `401` if the supplied key is missing or wrong.
The frontend reads `VITE_API_KEY` and sends it automatically.

## Run the backend and frontend

The frontend requires Node.js 20.19+ or 22.12+ and npm.

Use two PowerShell terminals from the project root. Start the local API in the
first terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then start the dashboard in the second terminal:

```powershell
Set-Location .\frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open the dashboard at `http://localhost:5173`. The API listens at
`http://127.0.0.1:8000`; its Swagger UI is at `http://127.0.0.1:8000/docs`.
The backend permits browser requests from `CORS_ORIGINS`, defaulting to the
local Vite origins on port 5173. To configure the frontend, copy
`frontend/.env.example` to `frontend/.env` and set `VITE_API_BASE_URL` and
`VITE_API_KEY` to the backend URL and the same API key configured in the
backend. Restart Vite after changing either value. Stop either server with
`Ctrl+C`.

The dashboard pages are Dashboard, Employee Updates, Daily Digest, Execution
History, and Error Logs. Dashboard values, updates, digests, execution records,
and logs are fetched from the API; no dashboard statistics are hardcoded.
New employee updates are validated and saved in SQLite for inclusion in the
next workflow run. The digest page can download the displayed JSON and offers
a simulated notification preview with a separate explicit approval step.

## API endpoints

| Method and path | Description |
| --- | --- |
| `GET /health` | Returns `{"status":"ok"}` when the API is responding. |
| `GET /employee-updates?limit=100` | Lists synthetic sample updates and submitted updates. |
| `POST /employee-updates` | Validates and stores a synthetic update for the next workflow run. |
| `POST /workflow/run` | Runs the local sample workflow, persists its execution, and returns the digest. |
| `POST /workflow/test` | Validates and processes one submitted synthetic employee update. Invalid updates return HTTP 422. |
| `GET /workflow/history?limit=20` | Returns recent workflow records; `limit` must be between 1 and 100. |
| `GET /workflow/logs?limit=100` | Returns recent redacted entries from the local execution log. |
| `GET /workflow/latest` | Returns the latest persisted digest, or HTTP 404 if none exists. |
| `POST /notification/preview` | Records a pending preview of the latest digest; it does not approve or send it. |
| `POST /notification/approve` | Records an explicit approval or rejection. Approved requests run only a local retry simulation, capped at three attempts. |

Example `POST /workflow/test` request:

```json
{
  "event_id": "api-demo-001",
  "employee_name": "Morgan Example",
  "completed_tasks": ["Reviewed the sample update"],
  "ongoing_tasks": ["Preparing a local test"],
  "blockers": [],
  "status": "in_progress",
  "timestamp": "2026-12-12T10:00:00Z"
}
```

Example `POST /notification/approve` request, using the ID returned by the
preview endpoint:

```json
{
  "notification_id": "<notification-id-from-preview>",
  "approved": true,
  "max_attempts": 3,
  "simulated_failure_attempts": 1
}
```

Set `approved` to `false` to reject a preview without attempts. The
`simulated_failure_attempts` field is for testing recovery behavior; it does
not cause a real delivery.

## Sample input and output

`sample-data/test-events.json` contains five fictional employee updates. A
sample event is:

```json
{
  "event_id": "evt-003",
  "employee_name": "Casey Patel",
  "completed_tasks": ["Reviewed the sample event format"],
  "ongoing_tasks": ["Connecting the local workflow stages"],
  "blockers": ["Waiting for the agreed event schema from the integration team"],
  "status": "blocked",
  "timestamp": "2026-12-12T09:10:00+05:30"
}
```

The generated `outputs/daily-digest.json` contains structured counts,
employee progress, blockers, and attention areas. On a fresh database, the
provided sample data produces a summary that includes:

```json
{
  "title": "DAILY STANDUP DIGEST",
  "total_employees": 5,
  "completed_task_count": 4,
  "ongoing_task_count": 3,
  "blocked_task_count": 1,
  "identified_blockers": [
    {
      "employee_name": "Casey Patel",
      "blocker": "Waiting for the agreed event schema from the integration team"
    }
  ]
}
```

The generation date is filled in at runtime. All names and updates in the
sample data and examples are synthetic.

## Testing

Run the complete test suite from the project root:

```powershell
python -m pytest -q
```

The tests cover API responses, validation and categorization, duplicate
handling across executions, digest output, SQLite persistence and migration,
database errors, secret redaction, mock notification retries, and explicit
approval.

Build and lint the frontend from its directory:

```powershell
Set-Location .\frontend
npm run lint
npm run build
```

## Limitations and future improvements

- The input data is synthetic and local; there is no scheduler or real company
  system connector.
- Notification previews and delivery attempts are simulated only.
- The API requires a shared API key. A key placed in `VITE_API_KEY` is included
  in the public frontend bundle and can be inspected by visitors; this is only
  a basic gate, not production-grade authentication. Use a server-side proxy or
  user-based authentication before exposing the service publicly.
- SQLite is suitable for this single-machine prototype; concurrent or
  multi-user deployments would need a production database and operational
  controls.
- Event IDs are treated as globally unique in the configured database. Reusing
  an ID is treated as a duplicate.
- `.env.example` files are not auto-loaded. The backend reads `DATABASE_PATH`,
  `API_KEY`, and `CORS_ORIGINS`; Vite reads `VITE_API_BASE_URL` and
  `VITE_API_KEY` at build time.

Possible next steps include adding authenticated access, scheduled execution,
retention policies, stronger operational monitoring, and carefully reviewed
connectors behind explicit authorization and approval.
