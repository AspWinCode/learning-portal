from datetime import datetime, timezone
from types import SimpleNamespace

from app.routers.codelab import _latest_course_student_reminders


def _row(student_id, course_id, sent_at):
    return SimpleNamespace(
        entity_id=student_id,
        details={"course_id": course_id},
        created_at=sent_at,
    )


def test_reminder_history_keeps_latest_row_per_student_and_course():
    newer = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
    older = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    rows = [_row(7, 42, newer), _row(7, 42, older), _row(8, 41, newer)]

    result = _latest_course_student_reminders(rows, 42)

    assert result == [{"student_id": 7, "sent_at": newer}]


def test_trainer_history_is_limited_to_allowed_students():
    sent_at = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
    rows = [_row(7, 42, sent_at), _row(8, 42, sent_at)]

    result = _latest_course_student_reminders(rows, 42, {8})

    assert result == [{"student_id": 8, "sent_at": sent_at}]
