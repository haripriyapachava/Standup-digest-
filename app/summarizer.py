"""Generate a readable, deterministic daily digest from workflow results."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parents[1] / "outputs" / "daily-digest.json"
)


def _plural(count: int, singular: str) -> str:
    """Format a count with a basic English singular or plural noun."""
    return f"{count} {singular if count == 1 else singular + 's'}"


def generate_digest(
    workflow_result: Mapping[str, Any],
    *,
    output_path: str | Path = DEFAULT_OUTPUT_PATH,
    generation_date: date | None = None,
) -> dict[str, Any]:
    """Build and save a human-readable digest from a workflow result.

    The input is the result returned by ``run_workflow``. Supplying
    ``generation_date`` makes output repeatable in tests and scheduled runs.
    """
    valid_events = workflow_result.get("valid_events")
    processed = workflow_result.get("digest")
    if not isinstance(valid_events, list):
        raise ValueError("workflow_result must contain a valid_events list.")
    if not isinstance(processed, Mapping):
        raise ValueError("workflow_result must contain a processed digest.")

    summary = processed.get("summary")
    categories = processed.get("categories")
    if not isinstance(summary, Mapping) or not isinstance(categories, Mapping):
        raise ValueError("The processed digest must contain summary and categories.")

    report_date = (generation_date or date.today()).isoformat()
    employee_data: dict[str, dict[str, Any]] = {}
    for event in valid_events:
        if not isinstance(event, Mapping):
            raise ValueError("valid_events must contain employee update objects.")

        employee_name = event["employee_name"]
        progress = employee_data.setdefault(
            employee_name,
            {
                "employee_name": employee_name,
                "completed_tasks": [],
                "ongoing_tasks": [],
                "blocked_tasks": [],
                "progress_summary": [],
            },
        )
        progress["completed_tasks"].extend(event["completed_tasks"])
        if event["status"] == "blocked":
            progress["blocked_tasks"].extend(event["ongoing_tasks"])
        else:
            progress["ongoing_tasks"].extend(event["ongoing_tasks"])

    employee_progress: list[dict[str, Any]] = []
    for employee_name in sorted(employee_data, key=str.casefold):
        progress = employee_data[employee_name]
        sentences = progress["progress_summary"]
        sentences.extend(
            f"{employee_name} completed {task}."
            for task in progress["completed_tasks"]
        )
        sentences.extend(
            f"{employee_name} is working on {task}."
            for task in progress["ongoing_tasks"]
        )
        sentences.extend(
            f"{employee_name} is blocked on {task}."
            for task in progress["blocked_tasks"]
        )
        if not sentences:
            sentences.append(f"{employee_name} reported no task updates.")
        employee_progress.append(progress)

    identified_blockers = [
        {
            "employee_name": blocker["employee_name"],
            "blocker": blocker["blocker"],
        }
        for blocker in categories.get("blockers", [])
    ]
    recommended_attention_areas = [
        f"Follow up with {blocker['employee_name']} on: {blocker['blocker']}"
        for blocker in identified_blockers
    ]

    total_employees = summary["total_employees"]
    completed_task_count = summary["completed_tasks"]
    ongoing_task_count = summary["ongoing_tasks"]
    blocked_task_count = summary["blocked_tasks"]
    if total_employees == 0:
        overall_summary = (
            "No employee updates were available, so team progress and blockers "
            "cannot be reported."
        )
    else:
        overall_summary = (
            f"The team reported {_plural(completed_task_count, 'completed task')}, "
            f"{_plural(ongoing_task_count, 'ongoing task')}, and "
            f"{_plural(blocked_task_count, 'blocked task')}. "
        )
        if identified_blockers:
            attention_verb = (
                "needs" if len(identified_blockers) == 1 else "need"
            )
            overall_summary += (
                f"{_plural(len(identified_blockers), 'reported blocker')} "
                f"{attention_verb} attention."
            )
        else:
            overall_summary += "No blockers were reported."

    progress_lines = [
        f"- {sentence}"
        for progress in employee_progress
        for sentence in progress["progress_summary"]
    ]
    if not progress_lines:
        progress_lines = ["- No employee updates were reported."]

    blocker_lines = [
        f"- {item['blocker']} - Assigned to {item['employee_name']}."
        for item in identified_blockers
    ]
    if not blocker_lines:
        blocker_lines = ["- No blockers reported."]

    attention_lines = [
        f"- {area}" for area in recommended_attention_areas
    ] or ["- No blocker-related attention areas reported."]

    readable_digest = "\n".join(
        [
            "DAILY STANDUP DIGEST",
            f"Generated: {report_date}",
            f"Total employees: {total_employees}",
            f"Completed tasks: {completed_task_count}",
            f"Ongoing tasks: {ongoing_task_count}",
            f"Blocked tasks: {blocked_task_count}",
            "",
            "Team Progress:",
            *progress_lines,
            "",
            "Blockers:",
            *blocker_lines,
            "",
            "Overall Summary:",
            overall_summary,
            "",
            "Recommended Attention Areas:",
            *attention_lines,
        ]
    )
    digest = {
        "title": "DAILY STANDUP DIGEST",
        "generation_date": report_date,
        "total_employees": total_employees,
        "completed_task_count": completed_task_count,
        "ongoing_task_count": ongoing_task_count,
        "blocked_task_count": blocked_task_count,
        "employee_progress": employee_progress,
        "identified_blockers": identified_blockers,
        "overall_team_progress_summary": overall_summary,
        "recommended_attention_areas": recommended_attention_areas,
        "readable_digest": readable_digest,
    }

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(digest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return digest
