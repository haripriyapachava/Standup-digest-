from pathlib import Path

from app.logger import get_recent_log_entries


def test_recent_log_entries_are_ordered_and_secrets_are_redacted(
    tmp_path: Path,
) -> None:
    log_path = tmp_path / "execution.log"
    log_path.write_text(
        "2026-12-12T10:00:00Z INFO standup_digest.api API ready\n"
        "2026-12-12T10:01:00Z WARNING standup_digest.workflow "
        "Duplicate employee event rejected.\n"
        "2026-12-12T10:02:00Z ERROR standup_digest.api "
        "password=TEST_ONLY_PASSWORD\n",
        encoding="utf-8",
    )

    entries = get_recent_log_entries(limit=2, log_path=log_path)

    assert [entry["level"] for entry in entries] == ["ERROR", "WARNING"]
    assert entries[0]["message"] == "password=[REDACTED]"
    assert entries[1]["message"] == "Duplicate employee event rejected."
