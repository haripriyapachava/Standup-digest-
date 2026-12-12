"""Categorize validated standup updates and calculate team totals."""

from collections.abc import Mapping, Sequence
from typing import Any


def process_updates(
    updates: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Transform valid updates into task categories, blockers, and totals.

    Tasks from an update with ``status == "blocked"`` are categorized as blocked
    rather than ongoing. Each blocked task retains the blockers reported by its
    employee.
    """
    completed_tasks: list[dict[str, Any]] = []
    ongoing_tasks: list[dict[str, Any]] = []
    blocked_tasks: list[dict[str, Any]] = []
    blockers: list[dict[str, str]] = []
    employees: set[str] = set()

    for update in updates:
        event_id = update["event_id"]
        employee_name = update["employee_name"]
        status = update["status"]
        employees.add(employee_name)

        for task in update["completed_tasks"]:
            completed_tasks.append(
                {
                    "event_id": event_id,
                    "employee_name": employee_name,
                    "task": task,
                }
            )

        task_category = blocked_tasks if status == "blocked" else ongoing_tasks
        for task in update["ongoing_tasks"]:
            task_record: dict[str, Any] = {
                "event_id": event_id,
                "employee_name": employee_name,
                "task": task,
            }
            if status == "blocked":
                task_record["blockers"] = list(update["blockers"])
            task_category.append(task_record)

        for blocker in update["blockers"]:
            blockers.append(
                {
                    "event_id": event_id,
                    "employee_name": employee_name,
                    "blocker": blocker,
                }
            )

    categories = {
        "completed_tasks": completed_tasks,
        "ongoing_tasks": ongoing_tasks,
        "blocked_tasks": blocked_tasks,
        "blockers": blockers,
    }
    summary = {
        "total_employees": len(employees),
        "completed_tasks": len(completed_tasks),
        "ongoing_tasks": len(ongoing_tasks),
        "blocked_tasks": len(blocked_tasks),
    }

    return {"categories": categories, "summary": summary}
