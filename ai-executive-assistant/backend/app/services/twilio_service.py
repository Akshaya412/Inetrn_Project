from twilio.rest import Client
from app.core.config import settings
from typing import Optional, Dict
import logging

logger = logging.getLogger(__name__)


def get_twilio_client() -> Optional[Client]:
    """Initialize Twilio client."""
    if not settings.TWILIO_ACCOUNT_SID or not settings.TWILIO_AUTH_TOKEN:
        logger.warning("Twilio credentials not configured — WhatsApp disabled")
        return None
    return Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


async def send_whatsapp_message(
    to_number: str,
    message: str,
    trigger_reason: str = "",
) -> Dict[str, str]:
    """Send a WhatsApp message via Twilio."""
    client = get_twilio_client()
    if not client:
        logger.warning("Twilio not configured, skipping WhatsApp send")
        return {"status": "skipped", "reason": "twilio_not_configured"}

    # Ensure number has whatsapp: prefix
    if not to_number.startswith("whatsapp:"):
        to_number = f"whatsapp:{to_number}"

    try:
        msg = client.messages.create(
            from_=settings.TWILIO_WHATSAPP_FROM,
            to=to_number,
            body=message,
        )
        logger.info(f"WhatsApp sent to {to_number}: SID={msg.sid}, Reason={trigger_reason}")
        return {
            "status": "sent",
            "sid": msg.sid,
            "to": to_number,
        }
    except Exception as e:
        logger.error(f"WhatsApp send error to {to_number}: {e}")
        return {"status": "failed", "error": str(e)}


def format_critical_email_alert(
    subject: str,
    sender: str,
    priority_score: float,
    summary: str,
) -> str:
    """Format a WhatsApp alert message for a critical email."""
    return (
        f"🚨 *URGENT Email Alert*\n\n"
        f"*From:* {sender}\n"
        f"*Subject:* {subject}\n"
        f"*Priority:* {priority_score:.0f}/100\n\n"
        f"*Summary:* {summary}\n\n"
        f"_Open your AI Assistant dashboard to respond._"
    )


def format_meeting_reminder_alert(
    meeting_title: str,
    start_time: str,
    meeting_link: str = "",
    minutes_until: int = 60,
) -> str:
    """Format a WhatsApp meeting reminder."""
    link_text = f"\n*Join:* {meeting_link}" if meeting_link else ""
    return (
        f"📅 *Meeting Reminder*\n\n"
        f"*{meeting_title}*\n"
        f"Starting in {minutes_until} minutes ({start_time})"
        f"{link_text}\n\n"
        f"_Check your agenda in the AI Assistant._"
    )


def format_deadline_alert(task_title: str, deadline: str, priority: str) -> str:
    """Format a deadline approaching WhatsApp alert."""
    priority_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(priority, "⚪")
    return (
        f"{priority_emoji} *Deadline Alert*\n\n"
        f"*Task:* {task_title}\n"
        f"*Due:* {deadline}\n"
        f"*Priority:* {priority.capitalize()}\n\n"
        f"_Mark complete in your AI Assistant._"
    )
