"""
Unified WhatsApp Notification Service
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Meta WhatsApp Cloud API (template-first for outbound) with Twilio sandbox fallback.

Meta requires *approved message templates* for proactive notifications outside the
24-hour customer service window. Free-form text only works after the user messages
your business number first.
"""

import httpx
import logging
import re
from typing import Optional, Dict, Any, List
from app.core.config import settings, get_meta_whatsapp_credentials

logger = logging.getLogger(__name__)

META_API_VERSION = "v22.0"
META_API_BASE = f"https://graph.facebook.com/{META_API_VERSION}"

# Meta errors that mean "use a template instead of free-form text"
_TEMPLATE_REQUIRED_CODES = {131047, 131051, 470, 131026}
# Meta errors that are permanent account/token issues — Twilio won't help either
# NOTE: 131030 (number not whitelisted) is intentionally NOT here so Twilio can
# be used as a fallback when the recipient isn't added to Meta's test whitelist.
_META_NO_FALLBACK_CODES = {190, 10, 200}


def _meta_is_configured() -> bool:
    creds = get_meta_whatsapp_credentials()
    return bool(creds["access_token"] and creds["phone_number_id"])


def _twilio_is_configured() -> bool:
    return bool(
        getattr(settings, "TWILIO_ACCOUNT_SID", None)
        and getattr(settings, "TWILIO_AUTH_TOKEN", None)
    )


def _normalize_phone(number: str) -> str:
    """Normalise to E.164 (+countrycode...) for display/logging."""
    number = (number or "").strip()
    if number.startswith("whatsapp:"):
        number = number[len("whatsapp:"):]
    # Keep digits and leading +
    cleaned = re.sub(r"[^\d+]", "", number)
    if cleaned and not cleaned.startswith("+"):
        cleaned = f"+{cleaned.lstrip('0')}"
    return cleaned


def _meta_to_field(number: str) -> str:
    """
    Format recipient for Meta API `to` field.
    Meta accepts + prefix; we always include country code.
    """
    return _normalize_phone(number)


def _parse_meta_error(data: dict) -> Dict[str, Any]:
    err = data.get("error", {})
    return {
        "error": err.get("message", str(data)),
        "error_code": err.get("code", 0),
        "error_subcode": err.get("error_subcode", 0),
        "fbtrace_id": err.get("fbtrace_id", ""),
    }


async def _send_via_meta_text(to_number: str, message: str) -> Dict[str, Any]:
    """Send a free-form text message (only works inside 24h customer window)."""
    to_field = _meta_to_field(to_number)
    creds = get_meta_whatsapp_credentials()
    phone_number_id = creds["phone_number_id"]
    access_token = creds["access_token"]

    url = f"{META_API_BASE}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_field,
        "type": "text",
        "text": {"preview_url": False, "body": message[:4096]},
    }

    logger.info(f"Meta WA text → to={to_field} | phone_id={phone_number_id}")

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        data = response.json()

    if response.status_code == 200 and "messages" in data:
        msg_id = data["messages"][0].get("id", "unknown")
        logger.info(f"✅ Meta WhatsApp text sent to {to_field}: ID={msg_id}")
        return {"status": "sent", "provider": "meta", "message_id": msg_id, "to": to_field, "mode": "text"}

    parsed = _parse_meta_error(data)
    logger.warning(
        f"⚠️  Meta WhatsApp text FAILED | HTTP {response.status_code} | "
        f"code={parsed['error_code']} | {parsed['error']}"
    )
    return {"status": "failed", "provider": "meta", "mode": "text", "to": to_field, **parsed}


async def _send_via_meta_template(
    to_number: str,
    template_name: str,
    language_code: str,
    body_params: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Send via an approved Meta message template."""
    to_field = _meta_to_field(to_number)
    creds = get_meta_whatsapp_credentials()
    phone_number_id = creds["phone_number_id"]
    access_token = creds["access_token"]

    template: Dict[str, Any] = {
        "name": template_name,
        "language": {"code": language_code},
    }
    if body_params:
        template["components"] = [
            {
                "type": "body",
                "parameters": [{"type": "text", "text": p[:1024]} for p in body_params],
            }
        ]

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_field,
        "type": "template",
        "template": template,
    }

    url = f"{META_API_BASE}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }

    logger.info(f"Meta WA template → to={to_field} | template={template_name}")

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        data = response.json()

    if response.status_code == 200 and "messages" in data:
        msg_id = data["messages"][0].get("id", "unknown")
        logger.info(f"✅ Meta WhatsApp template sent to {to_field}: ID={msg_id}")
        return {
            "status": "sent",
            "provider": "meta",
            "message_id": msg_id,
            "to": to_field,
            "mode": "template",
            "template": template_name,
        }

    parsed = _parse_meta_error(data)
    logger.warning(
        f"⚠️  Meta WhatsApp template FAILED | HTTP {response.status_code} | "
        f"code={parsed['error_code']} | template={template_name} | {parsed['error']}"
    )
    return {
        "status": "failed",
        "provider": "meta",
        "mode": "template",
        "template": template_name,
        "to": to_field,
        **parsed,
    }


async def _send_via_twilio(to_number: str, message: str) -> Dict[str, Any]:
    """Send via Twilio WhatsApp sandbox."""
    account_sid = settings.TWILIO_ACCOUNT_SID
    auth_token = settings.TWILIO_AUTH_TOKEN
    from_number = getattr(settings, "TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")

    to = _normalize_phone(to_number)
    if not to_number.startswith("whatsapp:"):
        to_number = f"whatsapp:{to}"
    if not from_number.startswith("whatsapp:"):
        from_number = f"whatsapp:{from_number}"

    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
    data = {"From": from_number, "To": to_number, "Body": message}

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(url, data=data, auth=(account_sid, auth_token))
        resp_data = response.json()

    if response.status_code in (200, 201) and resp_data.get("sid"):
        sid = resp_data["sid"]
        logger.info(f"✅ Twilio WhatsApp sent to {to_number}: SID={sid}")
        return {"status": "sent", "provider": "twilio", "message_id": sid, "to": to}
    else:
        error_msg = resp_data.get("message", str(resp_data))
        logger.error(f"❌ Twilio WhatsApp failed: {error_msg}")
        return {"status": "failed", "provider": "twilio", "error": error_msg, "to": to}


async def check_meta_whatsapp_status() -> Dict[str, Any]:
    """
    Verify Meta credentials and return actionable diagnostics (no secrets).
    """
    creds = get_meta_whatsapp_credentials()
    result: Dict[str, Any] = {
        "meta_configured": _meta_is_configured(),
        "twilio_configured": _twilio_is_configured(),
        "phone_number_id_set": bool(creds["phone_number_id"]),
        "access_token_set": bool(creds["access_token"]),
        "default_recipient": _normalize_phone(creds["whatsapp_to"]) if creds["whatsapp_to"] else "",
        "test_template": creds.get("test_template") or "hello_world",
        "notification_template": creds.get("notification_template") or "",
        "template_language": creds.get("template_language") or "en_US",
        "token_valid": False,
        "display_phone_number": "",
        "verified_name": "",
        "issues": [],
        "hints": [],
    }

    if not result["meta_configured"]:
        result["issues"].append("Meta WhatsApp is not configured (META_WA_ACCESS_TOKEN / META_WA_PHONE_NUMBER_ID).")
        if result["twilio_configured"]:
            result["hints"].append("Twilio sandbox is configured as fallback — join the sandbox on WhatsApp first.")
        return result

    if not result["default_recipient"]:
        result["issues"].append("No recipient number set (WHATSAPP_TO or Settings → WhatsApp Number).")

    if not result["notification_template"]:
        result["hints"].append(
            "Create a Meta template named 'ai_assistant_alert' (body: {{1}}) for full notification text, "
            "or message your business WhatsApp number first to open a 24h session."
        )

    try:
        headers = {"Authorization": f"Bearer {creds['access_token']}"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                f"{META_API_BASE}/{creds['phone_number_id']}",
                headers=headers,
                params={"fields": "display_phone_number,verified_name,quality_rating"},
            )
            if r.status_code == 200:
                data = r.json()
                result["token_valid"] = True
                result["display_phone_number"] = data.get("display_phone_number", "")
                result["verified_name"] = data.get("verified_name", "")
                if result["display_phone_number"]:
                    result["hints"].append(
                        f"Add {_normalize_phone(creds['whatsapp_to']) or 'your number'} as a test recipient "
                        f"in Meta Developer Console → WhatsApp → API Setup → phone numbers list."
                    )
                    result["hints"].append(
                        f"Optional: send any WhatsApp message to {result['display_phone_number']} "
                        "to open a 24-hour window for free-form text alerts."
                    )
            else:
                err = r.json().get("error", {})
                code = err.get("code", 0)
                msg = err.get("message", "Unknown error")
                result["issues"].append(f"Meta token/phone ID invalid: {msg}")
                if code == 190:
                    result["hints"].append(
                        "Regenerate a permanent System User token in Meta Business Manager "
                        "(temporary API Setup tokens expire in 24 hours)."
                    )
    except Exception as e:
        result["issues"].append(f"Could not reach Meta API: {e}")

    return result


async def send_whatsapp_message(
    to_number: str,
    message: str,
    trigger_reason: str = "",
    *,
    force_template: Optional[str] = None,
    prefer_text: bool = False,
    template_params: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Send a WhatsApp message.

    Strategy for test/development (recipient added in Meta console):
      1. Free-form text  — works immediately for whitelisted test recipients,
                           no template approval required.
      2. Custom template — used if free-form text fails (production scenario).
      3. Twilio sandbox  — final fallback.

    Args:
        force_template:   Force a specific template name instead of free-form text.
        prefer_text:      Already True by default for all meeting/alert sends.
        template_params:  List of {{1}}, {{2}} ... values for the custom template.
                          If not provided, the full message is passed as {{1}}.
    """
    if not to_number:
        logger.warning("WhatsApp: no recipient number provided — skipping")
        return {"status": "skipped", "reason": "no_recipient_number"}

    creds = get_meta_whatsapp_credentials()
    notification_template = creds.get("notification_template") or settings.META_WA_NOTIFICATION_TEMPLATE
    language = creds.get("template_language") or settings.META_WA_TEMPLATE_LANGUAGE or "en_US"

    logger.info(f"📱 WhatsApp → {_normalize_phone(to_number)} [{trigger_reason}]")

    meta_results: List[Dict[str, Any]] = []

    if _meta_is_configured():
        try:
            # If a specific template is forced, use it directly
            if force_template:
                r = await _send_via_meta_template(to_number, force_template, language)
                meta_results.append(r)
                if r["status"] == "sent":
                    return r

            # ── Step 1: Free-form text ──────────────────────────────────────
            # Works for test recipients added in Meta console (no 24h window needed).
            # This sends the actual meeting/alert message content directly.
            r_text = await _send_via_meta_text(to_number, message)
            meta_results.append(r_text)
            if r_text["status"] == "sent":
                return r_text

            text_error_code = r_text.get("error_code", 0)
            logger.info(
                f"Free-form text failed (code {text_error_code}) — trying template"
            )

            # ── Step 2: Custom notification template ───────────────────────
            # Required in production (outside 24h window). Passes template_params
            # if provided, otherwise falls back to full message as single {{1}} param.
            if notification_template and notification_template != "hello_world":
                params = template_params if template_params else [message]
                r_tmpl = await _send_via_meta_template(
                    to_number, notification_template, language, body_params=params
                )
                meta_results.append(r_tmpl)
                if r_tmpl["status"] == "sent":
                    return r_tmpl

            last = meta_results[-1]
            error_code = last.get("error_code", 0)
            if error_code in _META_NO_FALLBACK_CODES:
                return last

            logger.warning(
                f"Meta blocked (code {error_code}): {last.get('error')}. Falling back to Twilio…"
            )
        except Exception as e:
            logger.warning(f"Meta send exception: {e}. Falling back to Twilio…")

    # ── Step 3: Twilio sandbox fallback ────────────────────────────────────
    if _twilio_is_configured():
        try:
            return await _send_via_twilio(to_number, message)
        except Exception as e:
            logger.error(f"Twilio send exception: {e}")
            return {"status": "failed", "error": str(e), "to": _normalize_phone(to_number)}

    if meta_results:
        return meta_results[-1]

    logger.error("WhatsApp: neither Meta nor Twilio is configured")
    return {"status": "skipped", "reason": "no_whatsapp_provider_configured"}


async def send_meeting_notifications(
    organizer_name: str,
    meeting_title: str,
    start_utc: str,
    duration_minutes: int,
    meeting_link: str,
    attendee_emails: List[str],
    db_session=None,
    organizer_user_id: str = "",
    # kept for backwards-compat but intentionally ignored — no organizer msg
    organizer_phone: str = "",
) -> List[Dict[str, Any]]:
    """
    Send WhatsApp meeting invitations strictly to attendees.

    Rules:
    - Only sends to attendees whose email matches a Contact saved by the organizer
      AND that contact has a phone number stored.
    - Never sends to the organizer.
    - Never uses the WHATSAPP_TO / Settings number as a fallback.
    - If an attendee has no matching contact with a phone, they are silently skipped.
    """
    results = []

    if not attendee_emails:
        logger.info("send_meeting_notifications: no attendees — nothing to send")
        return results

    if not db_session:
        logger.warning("send_meeting_notifications: no db_session — cannot look up contacts")
        return results

    from sqlalchemy import select
    from app.models.contact import Contact

    for email in attendee_emails:
        try:
            q = await db_session.execute(
                select(Contact).where(
                    Contact.email == email,
                    Contact.user_id == organizer_user_id,
                    Contact.phone.isnot(None),
                )
            )
            contact = q.scalar_one_or_none()

            if not contact or not (contact.phone or "").strip():
                logger.info(
                    f"No phone in Contacts for attendee '{email}' "
                    f"(user {organizer_user_id}) — skipping WhatsApp"
                )
                results.append({
                    "recipient": email,
                    "status": "skipped",
                    "reason": "no_phone_in_contacts",
                })
                continue

            phone = contact.phone.strip()

            # Build the meeting detail string — used both as free-form text body
            # AND as the {{2}} parameter in the meeting_invitation template.
            meeting_details = (
                f"*{meeting_title}*\n"
                f"🕐 {start_utc}\n"
                f"⏱ Duration: {duration_minutes} min"
                + (f"\n🔗 Join: {meeting_link}" if meeting_link else "")
            )

            # Free-form text version (sent when Meta allows it — test recipients)
            attendee_msg = (
                f"📅 *Meeting Invitation*\n\n"
                f"You have been invited to a meeting by *{organizer_name}*.\n\n"
                f"{meeting_details}\n\n"
                f"_Please confirm your attendance._"
            )

            r = await send_whatsapp_message(
                to_number=phone,
                message=attendee_msg,
                trigger_reason="meeting_created_attendee",
                # Pass template params so the custom template also shows real content
                template_params=[organizer_name, meeting_details],
            )
            results.append({"recipient": email, "phone": phone, **r})
            logger.info(
                f"Meeting invitation WhatsApp → {email} ({phone}): {r.get('status')}"
            )
        except Exception as e:
            logger.error(f"Error sending WhatsApp to attendee {email}: {e}")

    return results


def format_critical_email_alert(
    subject: str,
    sender: str,
    priority_score: float,
    summary: str,
) -> str:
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
    link_text = f"\n*Join:* {meeting_link}" if meeting_link else ""
    return (
        f"📅 *Meeting Reminder*\n\n"
        f"*{meeting_title}*\n"
        f"Starting in {minutes_until} minutes ({start_time})"
        f"{link_text}\n\n"
        f"_Check your agenda in the AI Assistant._"
    )


def format_deadline_alert(task_title: str, deadline: str, priority: str) -> str:
    priority_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(
        priority, "⚪"
    )
    return (
        f"{priority_emoji} *Deadline Alert*\n\n"
        f"*Task:* {task_title}\n"
        f"*Due:* {deadline}\n"
        f"*Priority:* {priority.capitalize()}\n\n"
        f"_Mark complete in your AI Assistant._"
    )
