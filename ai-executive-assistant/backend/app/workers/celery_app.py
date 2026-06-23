from celery import Celery
from celery.schedules import crontab
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

celery_app = Celery(
    "ai_executive_assistant",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.email_poller",
        "app.workers.briefing_scheduler",
        "app.workers.reminder_checker",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_routes={
        "app.workers.email_poller.*": {"queue": "email"},
        "app.workers.briefing_scheduler.*": {"queue": "briefing"},
        "app.workers.reminder_checker.*": {"queue": "reminders"},
    },
    beat_schedule={
        "poll-emails-every-2-min": {
            "task": "app.workers.email_poller.poll_all_users",
            "schedule": settings.EMAIL_POLL_INTERVAL_SECONDS,
        },
        "check-reminders-every-15-min": {
            "task": "app.workers.reminder_checker.check_all_reminders",
            "schedule": settings.REMINDER_CHECK_INTERVAL_SECONDS,
        },
        "daily-briefing": {
            # Use crontab so BRIEFING_HOUR / BRIEFING_MINUTE config values are respected
            "task": "app.workers.briefing_scheduler.send_daily_briefings",
            "schedule": crontab(
                hour=settings.BRIEFING_HOUR,
                minute=settings.BRIEFING_MINUTE,
            ),
        },
    },
)
