from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from app.background_tasks import (
    task_absence_link_tasks,
    task_accounting_reminders,
    task_accounting_packages,
    task_accounting_bank,
    task_enp_status,
    task_academy_proactivity_scan,
    task_academy_scheduled_content,
    task_capture_monthly_snapshots,
    task_communication_queue,
    task_daily_task_digest,
    task_expire_student_discounts,
    task_google_contacts_sync,
    task_lesson_deduction_reconcile,
    task_owner_workspace_max_sync,
    task_owner_workspace_notification_email_dispatch,
    task_owner_workspace_notification_web_push_dispatch,
    task_owner_workspace_task_reminders,
    task_owner_workspace_task_recurrence,
    task_parent_weekly_digests,
    task_payment_overdue_tasks,
    task_payment_reminder_notifications,
    task_scheduled_messages,
    task_student_class_autopromo,
    task_tochka_auto_import,
    task_smm_due_publications,
    task_smm_due_plan_items,
    task_smm_metrics_collection,
    task_smm_pending_media,
)
from app.logging_config import configure_logging

configure_logging()
logger = logging.getLogger(__name__)


def _enqueue_fast_cycle_jobs() -> None:
    task_scheduled_messages.send()
    task_communication_queue.send()
    # Roll over old recurring tasks immediately after scheduler restart too.
    task_owner_workspace_task_recurrence.send()
    task_owner_workspace_notification_email_dispatch.send()
    task_owner_workspace_notification_web_push_dispatch.send()


def main() -> None:
    scheduler = BlockingScheduler()
    scheduler.add_job(lambda: task_enp_status.send(), "cron", minute="*/15", timezone="UTC", id="enp_status", max_instances=1)
    scheduler.add_job(lambda: task_accounting_bank.send(), "cron", minute=17, timezone="UTC", id="accounting_bank", max_instances=1)
    scheduler.add_job(lambda: task_accounting_packages.send(), "cron", hour="1,7,13,19", minute=5, timezone="UTC", id="accounting_packages", max_instances=1)
    scheduler.add_job(lambda: task_accounting_reminders.send(), "cron", minute="*/15", id="accounting_reminders", max_instances=1)
    scheduler.add_job(lambda: task_tochka_auto_import.send(), "interval", minutes=1, id="tochka_auto_import", max_instances=1)
    scheduler.add_job(lambda: task_payment_overdue_tasks.send(), "interval", days=1, id="payment_overdue_tasks", max_instances=1)
    scheduler.add_job(lambda: task_payment_reminder_notifications.send(), "cron", hour=9, minute=0, id="payment_reminder_notifications", max_instances=1)
    scheduler.add_job(lambda: task_parent_weekly_digests.send(), "interval", minutes=15, id="parent_weekly_digests", max_instances=1)
    scheduler.add_job(lambda: task_scheduled_messages.send(), "interval", minutes=1, id="scheduled_messages", max_instances=1)
    scheduler.add_job(lambda: task_smm_due_publications.send(), "interval", minutes=1, id="smm_due_publications", max_instances=1)
    scheduler.add_job(lambda: task_smm_metrics_collection.send(), "interval", hours=6, id="smm_metrics_collection", max_instances=1)
    scheduler.add_job(lambda: task_smm_due_plan_items.send(), "interval", minutes=15, id="smm_due_plan_items", max_instances=1)
    scheduler.add_job(lambda: task_smm_pending_media.send(), "interval", minutes=1, id="smm_pending_media", max_instances=1)
    scheduler.add_job(lambda: task_communication_queue.send(), "interval", minutes=1, id="communication_queue", max_instances=1)
    scheduler.add_job(lambda: task_owner_workspace_max_sync.send(), "interval", minutes=30, id="owner_workspace_max_sync", max_instances=1)
    scheduler.add_job(lambda: task_google_contacts_sync.send(), "interval", minutes=15, id="google_contacts_sync", max_instances=1)
    scheduler.add_job(lambda: task_owner_workspace_notification_email_dispatch.send(), "interval", minutes=1, id="owner_workspace_notification_email_dispatch", max_instances=1)
    scheduler.add_job(lambda: task_owner_workspace_notification_web_push_dispatch.send(), "interval", minutes=1, id="owner_workspace_notification_web_push_dispatch", max_instances=1)
    scheduler.add_job(lambda: task_owner_workspace_task_reminders.send(), "interval", minutes=1, id="owner_workspace_task_reminders", max_instances=1)
    scheduler.add_job(lambda: task_owner_workspace_task_recurrence.send(), "interval", minutes=15, id="owner_workspace_task_recurrence", max_instances=1)
    scheduler.add_job(lambda: task_student_class_autopromo.send(), "cron", month=9, day=1, hour=3, id="student_class_autopromo", max_instances=1)
    scheduler.add_job(lambda: task_absence_link_tasks.send(), "cron", hour=8, minute=0, id="absence_link_tasks", max_instances=1)
    scheduler.add_job(lambda: task_lesson_deduction_reconcile.send(), "interval", hours=1, id="lesson_deduction_reconcile", max_instances=1)
    scheduler.add_job(lambda: task_daily_task_digest.send(), "cron", hour=9, minute=0, id="daily_task_digest", max_instances=1)
    scheduler.add_job(lambda: task_academy_scheduled_content.send(), "interval", minutes=15, id="academy_scheduled_content", max_instances=1)
    scheduler.add_job(lambda: task_academy_proactivity_scan.send(), "cron", hour=7, minute=30, id="academy_proactivity_scan", max_instances=1)
    scheduler.add_job(lambda: task_expire_student_discounts.send(), "cron", hour=0, minute=10, id="expire_student_discounts", max_instances=1)
    scheduler.add_job(lambda: task_capture_monthly_snapshots.send(), "cron", day="last", hour=23, minute=50, id="capture_monthly_snapshots", max_instances=1)
    logger.info("Starting background scheduler")
    _enqueue_fast_cycle_jobs()
    scheduler.start()


if __name__ == "__main__":
    main()
