from __future__ import annotations

from app import dramatiq_broker as _dramatiq_broker  # noqa: F401 - configure Redis broker before actors are declared.
import dramatiq

from app.background_jobs import (
    run_absence_link_tasks,
    run_communication_queue,
    run_daily_task_digest,
    run_google_contacts_sync,
    run_lesson_deduction_reconcile,
    run_owner_workspace_max_sync,
    run_owner_workspace_notification_email_dispatch,
    run_owner_workspace_notification_web_push_dispatch,
    run_owner_workspace_task_reminders,
    run_owner_workspace_task_recurrence,
    run_parent_weekly_digests,
    run_payment_overdue_tasks,
    run_payment_reminder_notifications,
    run_academy_ingest_expertise,
    run_academy_proactivity_scan,
    run_academy_scheduled_content,
    run_capture_monthly_snapshots,
    run_expire_student_discounts,
    run_scheduled_messages,
    run_student_class_autopromo,
    run_tochka_auto_import,
    run_transcription,
    run_smm_publication,
    run_smm_due_publications,
    run_smm_metrics_collection,
    run_smm_due_plan_items,
    run_smm_pending_media,
)
from app.services.email_broadcast_service import send_broadcast as _send_broadcast


@dramatiq.actor(queue_name="periodic")
def task_tochka_auto_import() -> None:
    run_tochka_auto_import()


@dramatiq.actor(queue_name="periodic")
def task_payment_overdue_tasks() -> None:
    run_payment_overdue_tasks()


@dramatiq.actor(queue_name="periodic")
def task_payment_reminder_notifications() -> None:
    run_payment_reminder_notifications()


@dramatiq.actor(queue_name="periodic")
def task_parent_weekly_digests() -> None:
    run_parent_weekly_digests()


@dramatiq.actor(queue_name="periodic")
def task_student_class_autopromo() -> None:
    run_student_class_autopromo()


@dramatiq.actor(queue_name="periodic")
def task_absence_link_tasks() -> None:
    run_absence_link_tasks()


@dramatiq.actor(queue_name="periodic")
def task_lesson_deduction_reconcile() -> None:
    run_lesson_deduction_reconcile()


@dramatiq.actor(queue_name="delivery")
def task_scheduled_messages() -> None:
    run_scheduled_messages()


@dramatiq.actor(queue_name="periodic")
def task_smm_due_plan_items() -> None:
    run_smm_due_plan_items()


@dramatiq.actor(queue_name="delivery", max_retries=0)
def task_smm_pending_media() -> None:
    run_smm_pending_media()


@dramatiq.actor(queue_name="delivery")
def task_communication_queue() -> None:
    run_communication_queue()


@dramatiq.actor(queue_name="delivery")
def task_owner_workspace_max_sync() -> None:
    run_owner_workspace_max_sync()


@dramatiq.actor(queue_name="delivery", max_retries=0)
def task_google_contacts_sync() -> None:
    run_google_contacts_sync()


@dramatiq.actor(queue_name="delivery")
def task_owner_workspace_notification_email_dispatch() -> None:
    run_owner_workspace_notification_email_dispatch()


@dramatiq.actor(queue_name="delivery")
def task_owner_workspace_notification_web_push_dispatch() -> None:
    run_owner_workspace_notification_web_push_dispatch()


@dramatiq.actor(queue_name="periodic", max_retries=0)
def task_enp_status():
    from app.services.enp import reconcile
    from app.database import SessionLocal
    reconcile(SessionLocal)


@dramatiq.actor(queue_name="periodic", max_retries=0)
def task_accounting_bank():
    from app.services.book_bank import sync_all
    sync_all()


@dramatiq.actor(queue_name="periodic")
def task_accounting_packages() -> None:
    from app.services.book_reports import daily_packages

    daily_packages()


@dramatiq.actor(queue_name="periodic")
def task_accounting_reminders() -> None:
    from app.services.accounting import run_accounting_reminders

    run_accounting_reminders()


@dramatiq.actor(queue_name="periodic")
def task_owner_workspace_task_reminders() -> None:
    run_owner_workspace_task_reminders()


@dramatiq.actor(queue_name="periodic")
def task_owner_workspace_task_recurrence() -> None:
    run_owner_workspace_task_recurrence()


@dramatiq.actor(queue_name="periodic")
def task_daily_task_digest() -> None:
    run_daily_task_digest()


@dramatiq.actor(queue_name="periodic")
def task_academy_scheduled_content() -> None:
    run_academy_scheduled_content()


@dramatiq.actor(queue_name="periodic")
def task_academy_proactivity_scan() -> None:
    run_academy_proactivity_scan()


@dramatiq.actor(queue_name="periodic")
def task_expire_student_discounts() -> None:
    run_expire_student_discounts()


@dramatiq.actor(queue_name="periodic")
def task_capture_monthly_snapshots() -> None:
    run_capture_monthly_snapshots()


@dramatiq.actor(queue_name="delivery", max_retries=1, time_limit=3_600_000)
def task_academy_ingest_expertise(source_id: int) -> None:
    run_academy_ingest_expertise(source_id)


@dramatiq.actor(queue_name="delivery", max_retries=0)
def task_transcribe_audio(transcription_id: int) -> None:
    run_transcription(transcription_id)


@dramatiq.actor(queue_name="delivery", max_retries=3, min_backoff=30, max_backoff=900)
def task_smm_publication(publication_id: int) -> None:
    run_smm_publication(publication_id)


@dramatiq.actor(queue_name="periodic")
def task_smm_due_publications() -> None:
    run_smm_due_publications()


@dramatiq.actor(queue_name="periodic", max_retries=0)
def task_smm_metrics_collection() -> None:
    run_smm_metrics_collection()


@dramatiq.actor(queue_name="delivery", max_retries=0)
def task_send_email_broadcast(broadcast_id: int) -> None:
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        _send_broadcast(db, broadcast_id)
    finally:
        db.close()


@dramatiq.actor(queue_name="delivery", max_retries=3, min_backoff=30, max_backoff=900)
def task_max_broadcast_target(target_id: int) -> None:
    from app.services.max_broadcast import process_max_broadcast_target
    process_max_broadcast_target(target_id)
