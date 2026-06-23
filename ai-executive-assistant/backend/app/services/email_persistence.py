"""Persist processed emails from the email agent into the database."""
from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.email import Email, EmailSummary, EmailCategory
from app.services.ai_service import _rule_based_priority_score, _rule_based_category, score_to_category
import logging

logger = logging.getLogger(__name__)

_CATEGORY_MAP = {
    "critical": EmailCategory.CRITICAL,
    "high_priority": EmailCategory.HIGH_PRIORITY,
    "medium_priority": EmailCategory.MEDIUM_PRIORITY,
    "low_priority": EmailCategory.LOW_PRIORITY,
    "promotions": EmailCategory.PROMOTIONS,
    "spam": EmailCategory.SPAM,
    "unclassified": EmailCategory.UNCLASSIFIED,
}


def _parse_category(value) -> EmailCategory:
    if isinstance(value, EmailCategory):
        return value
    if isinstance(value, str):
        return _CATEGORY_MAP.get(value.lower(), EmailCategory.UNCLASSIFIED)
    return EmailCategory.UNCLASSIFIED


def _parse_received_at(value) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value, tz=timezone.utc).replace(tzinfo=None)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            pass
    return datetime.utcnow()


async def persist_processed_emails(user_id, summarized_emails: list) -> int:
    """Upsert emails and summaries from agent output. Returns count saved."""
    if not summarized_emails:
        return 0

    uid = UUID(str(user_id)) if not isinstance(user_id, UUID) else user_id
    saved = 0

    async with AsyncSessionLocal() as db:
        for item in summarized_emails:
            gmail_id = item.get("gmail_id")
            if not gmail_id:
                continue

            result = await db.execute(select(Email).where(Email.gmail_id == gmail_id))
            email = result.scalar_one_or_none()

            if not email:
                email = Email(user_id=uid, gmail_id=gmail_id)
                db.add(email)

            email.thread_id = item.get("thread_id")
            email.subject = item.get("subject", "(No Subject)")
            email.sender = item.get("sender", "")
            email.sender_email = item.get("sender_email") or item.get("sender", "")
            email.recipients = item.get("recipients") or []
            email.body_text = item.get("body_text")
            email.body_html = item.get("body_html")
            email.snippet = item.get("snippet")
            email.labels = item.get("labels") or []
            email.category = _parse_category(item.get("category"))
            raw_score = float(item.get("priority_score", 0))
            email.priority_score = raw_score
            # Always sync category to score — never let them disagree
            email.category = _parse_category(score_to_category(raw_score))
            email.sentiment = item.get("sentiment")
            email.has_attachments = bool(item.get("has_attachments"))
            email.received_at = _parse_received_at(item.get("received_at"))

            await db.flush()

            summary_data = item.get("summary") or {}
            replies = item.get("reply_suggestions") or {}
            if summary_data or replies:
                if not email.summary:
                    email.summary = EmailSummary()
                    db.add(email.summary)
                email.summary.email_id = email.id
                email.summary.one_line = summary_data.get("one_line", "")
                email.summary.detailed = summary_data.get("detailed", "")
                email.summary.action_items = summary_data.get("action_items", [])
                email.summary.reply_formal = replies.get("formal") or summary_data.get("reply_formal")
                email.summary.reply_casual = replies.get("casual") or summary_data.get("reply_casual")
                email.summary.reply_executive = replies.get("executive") or summary_data.get("reply_executive")
                email.summary.meeting_request_detected = bool(
                    item.get("meeting_request_detected")
                    or summary_data.get("meeting_request_detected")
                )

            saved += 1

        await db.commit()

    logger.info(f"Persisted {saved} emails for user {uid}")
    return saved


async def persist_raw_emails(user_id, raw_emails: list) -> int:
    """
    Persist raw emails from Gmail fetch (without AI enrichment).

    This provides immediate visibility in the inbox while AI processing
    runs in the background. Emails already in the DB are skipped.
    """
    if not raw_emails:
        return 0

    uid = UUID(str(user_id)) if not isinstance(user_id, UUID) else user_id
    saved = 0

    async with AsyncSessionLocal() as db:
        for item in raw_emails:
            gmail_id = item.get("gmail_id")
            if not gmail_id:
                continue

            # Check if already exists
            result = await db.execute(select(Email).where(Email.gmail_id == gmail_id))
            email = result.scalar_one_or_none()

            if not email:
                email = Email(user_id=uid, gmail_id=gmail_id)
                db.add(email)
                saved += 1

            # Update fields (always, in case email was updated in Gmail)
            email.thread_id = item.get("thread_id")
            email.subject = item.get("subject", "(No Subject)")
            email.sender = item.get("sender", "")
            email.sender_email = item.get("sender_email") or item.get("sender", "")
            email.recipients = item.get("recipients") or []
            email.body_text = item.get("body_text")
            email.body_html = item.get("body_html")
            email.snippet = item.get("snippet")
            email.labels = item.get("labels") or []
            email.has_attachments = bool(item.get("has_attachments"))
            email.received_at = _parse_received_at(item.get("received_at"))

            # Apply rule-based scoring immediately — always update so emails never show wrong priorities.
            # The AI enrichment background task will overwrite this with a more accurate AI score.
            content = (
                item.get("body_text") or item.get("snippet") or ""
            ).strip()[:800]
            subject = item.get("subject", "")
            sender = item.get("sender", "")

            # Always apply rule-based scoring on every sync (overrides stale/wrong scores)
            score = _rule_based_priority_score(subject, sender, content)
            email.priority_score = score
            # Derive category directly from score — they will ALWAYS be in sync
            email.category = _parse_category(score_to_category(score))
            logger.debug(f"Rule-based score for '{subject[:40]}': {score:.0f} [{score_to_category(score)}]")

        await db.commit()

    logger.info(f"Persisted {saved} raw emails for user {uid} (total processed: {len(raw_emails)})")
    return saved

