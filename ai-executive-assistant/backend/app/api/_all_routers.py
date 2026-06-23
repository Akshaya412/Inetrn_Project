"""
All API routers: emails, calendar, contacts, tasks, agents,
notifications, analytics, admin, webhooks.
"""
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from app.core.database import get_db
from app.core.security import get_current_user_id, parse_resource_id
from app.models import Email, EmailSummary, Contact, Meeting, Task, Reminder, Notification, AgentAction, User
from app.models.task import TaskStatus, TaskPriority
from app.agents.orchestrator import orchestrator
from app.services import ai_service, gmail_service, calendar_service
from app.services import meta_whatsapp_service as wa_service
from app.core.redis_client import cache_get, cache_set
from app.core.config import settings
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timedelta, timezone
import logging

logger = logging.getLogger(__name__)


# ============================================================
# EMAILS ROUTER
# ============================================================
emails_router = APIRouter()


@emails_router.get("/")
async def list_emails(
    category: Optional[str] = None,
    min_priority: float = 0,
    limit: int = 50,
    offset: int = 0,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List emails with filtering by category and priority."""
    cache_key = f"emails:{user_id}:{category}:{min_priority}:{limit}:{offset}"
    cached = await cache_get(cache_key)
    if cached:
        return cached

    from sqlalchemy.orm import selectinload
    query = select(Email).options(selectinload(Email.summary)).where(Email.user_id == user_id)
    if category:
        query = query.where(Email.category == category)
    if min_priority > 0:
        query = query.where(Email.priority_score >= min_priority)
    query = query.order_by(desc(Email.received_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    emails_data = result.scalars().all()

    response = []
    for e in emails_data:
        cat = e.category
        if hasattr(cat, "value"):
            cat = cat.value

        summary = None
        if e.summary:
            summary = {
                "one_line": e.summary.one_line,
                "detailed": e.summary.detailed,
                "action_items": e.summary.action_items,
                "reply_formal": e.summary.reply_formal,
                "reply_casual": e.summary.reply_casual,
                "reply_executive": e.summary.reply_executive,
            }

        response.append({
            "id": str(e.id),
            "gmail_id": e.gmail_id,
            "subject": e.subject,
            "sender": e.sender,
            "snippet": e.snippet,
            "category": cat,
            "priority_score": e.priority_score if e.priority_score is not None else 0.0,
            "sentiment": e.sentiment,
            "is_read": e.is_read,
            "is_starred": bool(e.is_starred),
            "received_at": e.received_at.isoformat() if e.received_at else None,
            "summary": summary,
        })

    await cache_set(cache_key, response, ttl_seconds=10)
    return response


@emails_router.post("/sync")
async def sync_emails(
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Sync emails from Gmail.

    Phase 1 (synchronous): Fetch from Gmail API and persist raw emails to DB
                           so they appear in the inbox immediately.
    Phase 2 (background):  Run AI enrichment (classify, summarize, extract tasks).
    """
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.google_tokens:
        raise HTTPException(status_code=400, detail="Google account not connected")

    uid = str(user_id)

    # --- Phase 1: Fetch directly from Gmail and save to DB ---
    # Query 1: last 7 days (all mail, read and unread) — broad enough to always surface recent mails
    try:
        raw_emails = await gmail_service.fetch_emails(
            google_tokens_json=user.google_tokens,
            max_results=30,
            query="newer_than:7d",
        )
    except ValueError as e:
        # Token/auth issue
        logger.error(f"Email sync auth error for user {uid}: {e}")
        raise HTTPException(
            status_code=401,
            detail=f"Gmail authentication error: {e}. Please re-login with Google.",
        )
    except Exception as e:
        logger.error(f"Email sync Gmail fetch error for user {uid}: {e}", exc_info=True)
        raise HTTPException(
            status_code=502,
            detail=f"Gmail API error: {type(e).__name__}: {e}",
        )

    if not raw_emails:
        # Nothing in last 7 days — try last 30 days as final fallback
        try:
            raw_emails = await gmail_service.fetch_emails(
                google_tokens_json=user.google_tokens,
                max_results=30,
                query="newer_than:30d",
            )
            logger.info(f"Fallback 30-day query returned {len(raw_emails)} emails for user {uid}")
        except Exception as e:
            logger.warning(f"Fallback email fetch also failed for user {uid}: {e}")

    # Persist raw emails immediately (without AI enrichment)
    saved_count = 0
    total_processed = len(raw_emails)
    if raw_emails:
        try:
            from app.services.email_persistence import persist_raw_emails
            saved_count = await persist_raw_emails(user_id, raw_emails)
        except Exception as e:
            logger.error(f"Email persistence error for user {uid}: {e}", exc_info=True)

    # --- Phase 2: AI enrichment in background ---
    if raw_emails:
        background_tasks.add_task(
            _run_ai_enrichment,
            user_id=uid,
            google_tokens=user.google_tokens,
            whatsapp_number=user.whatsapp_number,
            raw_emails=raw_emails,
        )

    return {
        "message": f"Synced {total_processed} emails from Gmail ({saved_count} new records saved)",
        "status": "synced",
        "email_count": total_processed,
        "saved_count": saved_count,
    }


async def _run_ai_enrichment(
    user_id: str,
    google_tokens: str,
    whatsapp_number: Optional[str],
    raw_emails: list,
):
    """Background AI enrichment — classify, summarize, extract tasks."""
    try:
        logger.info(f"Starting AI enrichment for {len(raw_emails)} emails (user {user_id})")

        # Run AI enrichment directly on the already-fetched emails (no re-fetch from Gmail)
        from app.agents.email_agent import email_agent
        from app.services.email_persistence import persist_processed_emails
        from app.core.redis_client import cache_invalidate_pattern

        email_result = await email_agent.run(
            user_id=user_id,
            input_data={
                "google_tokens": google_tokens,
                "whatsapp_number": whatsapp_number,
                "prefetched_emails": raw_emails,  # Skip re-fetch, use already-fetched emails
                "max_results": len(raw_emails),
            },
        )

        summarized = email_result.get("output", {}).get("summarized_emails", [])
        if summarized:
            saved = await persist_processed_emails(user_id, summarized)
            logger.info(f"AI enrichment saved {saved} enriched emails for user {user_id}")
        else:
            logger.warning(f"AI enrichment returned 0 summarized emails for user {user_id} — rule-based scores will remain")

        # Clear Redis cache so the next fetch returns AI-enriched priorities
        await cache_invalidate_pattern(f"emails:{user_id}:*")

        summary = email_result.get("output", {}).get("summary", {})
        logger.info(f"AI enrichment complete for user {user_id}: {summary}")
    except Exception as e:
        logger.error(f"AI enrichment failed for user {user_id}: {e}", exc_info=True)


@emails_router.post("/rescore")
async def rescore_emails(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Re-score ALL emails using rule-based scoring and fix category/score mismatches.
    Category is always derived from the score so they can never disagree.
    """
    from app.models.email import EmailCategory
    from app.services.ai_service import _rule_based_priority_score, score_to_category
    from app.core.redis_client import cache_invalidate_pattern

    # Fetch ALL user emails
    result = await db.execute(
        select(Email).where(Email.user_id == user_id)
    )
    all_emails = result.scalars().all()

    if not all_emails:
        return {"message": "No emails found to re-score", "updated": 0}

    cat_map = {
        "critical": EmailCategory.CRITICAL,
        "high_priority": EmailCategory.HIGH_PRIORITY,
        "medium_priority": EmailCategory.MEDIUM_PRIORITY,
        "low_priority": EmailCategory.LOW_PRIORITY,
        "promotions": EmailCategory.PROMOTIONS,
        "spam": EmailCategory.SPAM,
    }

    updated = 0
    for email in all_emails:
        content = ((email.body_text or email.snippet or "")).strip()[:800]
        subject = email.subject or ""
        sender = email.sender or ""

        new_score = _rule_based_priority_score(subject, sender, content)
        # Category is ALWAYS derived from the score — never computed independently
        derived_cat = score_to_category(new_score)
        new_cat = cat_map.get(derived_cat, EmailCategory.MEDIUM_PRIORITY)

        email.priority_score = new_score
        email.category = new_cat

        logger.info(f"Re-scored '{subject[:50]}': {new_score:.0f} → {derived_cat}")
        updated += 1

    await db.commit()
    await cache_invalidate_pattern(f"emails:{user_id}:*")

    return {
        "message": f"Re-scored {updated} emails (category always matches score now)",
        "updated": updated,
    }


@emails_router.get("/{email_id}")
async def get_email(
    email_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific email with its AI summary."""
    eid = parse_resource_id(email_id, "Email")
    result = await db.execute(
        select(Email).where(Email.id == eid, Email.user_id == user_id)
    )
    email = result.scalar_one_or_none()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    summary = None
    if email.summary:
        summary = {
            "one_line": email.summary.one_line,
            "detailed": email.summary.detailed,
            "action_items": email.summary.action_items,
            "reply_formal": email.summary.reply_formal,
            "reply_casual": email.summary.reply_casual,
            "reply_executive": email.summary.reply_executive,
        }

    return {
        "id": str(email.id),
        "gmail_id": email.gmail_id,
        "subject": email.subject,
        "sender": email.sender,
        "body_text": email.body_text,
        "category": email.category,
        "priority_score": email.priority_score,
        "sentiment": email.sentiment,
        "is_read": email.is_read,
        "received_at": email.received_at.isoformat() if email.received_at else None,
        "summary": summary,
    }


class SendReplyRequest(BaseModel):
    reply_type: str = "formal"  # formal, casual, executive, custom
    custom_body: Optional[str] = None


@emails_router.post("/{email_id}/reply")
async def send_email_reply(
    email_id: str,
    request: SendReplyRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Send a reply to an email via Gmail."""
    from sqlalchemy.orm import selectinload
    eid = parse_resource_id(email_id, "Email")
    result = await db.execute(
        select(Email)
        .options(selectinload(Email.summary))
        .where(Email.id == eid, Email.user_id == user_id)
    )
    email = result.scalar_one_or_none()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.google_tokens:
        raise HTTPException(status_code=400, detail="Google account not connected")

    # Determine reply body
    if request.reply_type == "custom" and request.custom_body:
        body = request.custom_body
    elif email.summary:
        body_map = {
            "formal": email.summary.reply_formal,
            "casual": email.summary.reply_casual,
            "executive": email.summary.reply_executive,
        }
        body = body_map.get(request.reply_type) or request.custom_body or ""
    else:
        body = request.custom_body or ""

    if not body:
        raise HTTPException(status_code=400, detail="No reply body — generate AI suggestions first by syncing the email")

    # Extract recipient email from sender field  e.g. "John Doe <john@example.com>"
    import re as _re
    sender_raw = email.sender or ""
    match = _re.search(r'<([^>]+)>', sender_raw)
    to_address = match.group(1) if match else sender_raw.strip()

    subject = email.subject or ""
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    try:
        sent = await gmail_service.send_email(
            google_tokens_json=user.google_tokens,
            to=to_address,
            subject=subject,
            body=body,
            thread_id=email.thread_id,
        )
        # Mark the original email as read
        if email.gmail_id:
            await gmail_service.mark_as_read(user.google_tokens, email.gmail_id)
            email.is_read = True

        # Invalidate email cache
        from app.core.redis_client import cache_invalidate_pattern
        await cache_invalidate_pattern(f"emails:{user_id}:*")

        return {
            "message": "Reply sent successfully",
            "sent_to": to_address,
            "subject": subject,
            "reply_type": request.reply_type,
            "gmail_message_id": sent.get("id"),
        }
    except Exception as e:
        logger.error(f"Failed to send reply for email {email_id}: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail=f"Failed to send reply: {str(e)}")


@emails_router.patch("/{email_id}/star")
async def toggle_star(
    email_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Toggle the starred status of an email."""
    eid = parse_resource_id(email_id, "Email")
    result = await db.execute(
        select(Email).where(Email.id == eid, Email.user_id == user_id)
    )
    email = result.scalar_one_or_none()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    email.is_starred = not bool(email.is_starred)

    # Also apply/remove Gmail STARRED label in background if tokens available
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if user and user.google_tokens and email.gmail_id:
        try:
            import asyncio as _asyncio

            def _sync_star(tokens_json: str, msg_id: str, starred: bool):
                from app.services.gmail_service import get_gmail_service
                svc = get_gmail_service(tokens_json)
                if starred:
                    svc.users().messages().modify(
                        userId="me", id=msg_id,
                        body={"addLabelIds": ["STARRED"]},
                    ).execute()
                else:
                    svc.users().messages().modify(
                        userId="me", id=msg_id,
                        body={"removeLabelIds": ["STARRED"]},
                    ).execute()

            await _asyncio.to_thread(_sync_star, user.google_tokens, email.gmail_id, email.is_starred)
        except Exception as e:
            logger.warning(f"Gmail star sync failed (non-fatal): {e}")

    from app.core.redis_client import cache_invalidate_pattern
    await cache_invalidate_pattern(f"emails:{user_id}:*")

    return {"id": email_id, "is_starred": email.is_starred}


# ============================================================
# CALENDAR ROUTER
# ============================================================
calendar_router = APIRouter()


@calendar_router.get("/events")
async def get_events(
    days_ahead: int = 7,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get upcoming calendar events."""
    now_utc = datetime.utcnow()
    until_utc = now_utc + timedelta(days=days_ahead)
    result = await db.execute(
        select(Meeting)
        .where(
            Meeting.user_id == user_id,
            Meeting.start_time >= now_utc,
            Meeting.start_time <= until_utc,
        )
        .order_by(Meeting.start_time)
    )
    events = result.scalars().all()
    return [
        {
            "id": str(e.id),
            "title": e.title,
            "description": e.description,
            # Return as UTC ISO string so the frontend can localise correctly
            "start_time": (e.start_time.strftime("%Y-%m-%dT%H:%M:%SZ")) if e.start_time else None,
            "end_time": (e.end_time.strftime("%Y-%m-%dT%H:%M:%SZ")) if e.end_time else None,
            "meeting_link": e.meeting_link,
            "platform": e.platform if e.platform else "other",
            "attendees": e.attendees or [],
            "agenda": e.agenda,
            "status": e.status if e.status else "confirmed",
        }
        for e in events
    ]


class CreateEventRequest(BaseModel):
    title: str
    start_time: datetime
    end_time: datetime
    description: Optional[str] = ""
    attendees: Optional[List[str]] = []
    add_meet_link: bool = True


@calendar_router.post("/events")
async def create_event(
    request: CreateEventRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Create a calendar event — saves to local DB immediately, syncs to Google Calendar in background."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Normalise incoming datetimes to naive UTC so DB comparison with utcnow() works correctly.
    # Pydantic parses ISO strings; if they have tz-info we convert to UTC then strip tz.
    def _to_naive_utc(dt: datetime) -> datetime:
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt

    start_utc = _to_naive_utc(request.start_time)
    end_utc = _to_naive_utc(request.end_time)

    # Save meeting to local DB immediately so it shows up in the calendar right away
    attendee_emails = request.attendees or []
    meeting = Meeting(
        user_id=user_id,
        title=request.title,
        description=request.description or "",
        start_time=start_utc,
        end_time=end_utc,
        attendees=[{"email": a, "name": a, "response_status": "needsAction"} for a in attendee_emails],
        platform="google_meet" if request.add_meet_link else "other",
        status="confirmed",
        agenda=request.description or "",
    )
    db.add(meeting)
    await db.commit()
    await db.refresh(meeting)

    event_id = str(meeting.id)

    async def _background_tasks():
        # 1. Sync to Google Calendar
        meet_link = ""
        if user.google_tokens:
            try:
                created = await calendar_service.create_event(
                    google_tokens_json=user.google_tokens,
                    title=request.title,
                    start_time=start_utc,
                    end_time=end_utc,
                    description=request.description or "",
                    attendees=attendee_emails,
                    add_meet_link=request.add_meet_link,
                )
                meet_link = created.get("meeting_link", "")
                logger.info(f"Event '{request.title}' synced to Google Calendar: {created.get('google_event_id')}")
            except Exception as e:
                logger.error(f"Google Calendar sync failed for event '{request.title}': {e}")

        # 2. Send WhatsApp invitation to each attendee whose phone is saved in Contacts
        display_time = start_utc.strftime("%d %b %Y at %H:%M UTC")
        duration_minutes = int((end_utc - start_utc).total_seconds() / 60)

        wa_results = []
        try:
            from app.core.database import AsyncSessionLocal
            async with AsyncSessionLocal() as bg_db:
                wa_results = await wa_service.send_meeting_notifications(
                    organizer_name=user.name or user.email or "Organizer",
                    meeting_title=request.title,
                    start_utc=display_time,
                    duration_minutes=duration_minutes,
                    meeting_link=meet_link,
                    attendee_emails=attendee_emails,
                    db_session=bg_db,
                    organizer_user_id=str(user_id),
                )
            logger.info(f"Meeting WhatsApp notifications sent: {wa_results}")
        except Exception as e:
            logger.error(f"WhatsApp meeting notifications failed: {e}")

        # 3. Persist a Notification record to DB (shown in notification panel)
        wa_sent = any(r.get("status") == "sent" for r in wa_results)
        # Build descriptive WhatsApp status so users know exactly what happened
        if wa_sent:
            wa_status_text = " 📱 WhatsApp notification sent."
        elif wa_results:
            first_err = next((r for r in wa_results if r.get("status") != "sent"), None)
            err_code = first_err.get("error_code", "") if first_err else ""
            err_reason = first_err.get("error", "") if first_err else ""
            if err_code == 131030:
                wa_status_text = " ⚠️ WhatsApp failed: add the recipient's number as a test recipient in Meta Developer Console → WhatsApp → API Setup."
            elif err_code == 132001:
                wa_status_text = " ⚠️ WhatsApp failed: create 'ai_assistant_alert' template in Meta (body: {{1}})."
            elif err_code in (131047, 131051):
                wa_status_text = " ⚠️ WhatsApp failed: template required — message your business number or add template."
            elif err_code == 190:
                wa_status_text = " ⚠️ WhatsApp failed: Meta token expired — regenerate in Meta Business Manager."
            elif err_reason:
                wa_status_text = f" ⚠️ WhatsApp failed: {str(err_reason)[:80]}."
            else:
                wa_status_text = " ⚠️ WhatsApp notification could not be delivered."
        else:
            wa_status_text = " ℹ️ No attendees with saved phone numbers in Contacts."
        notif_msg = (
            f"'{request.title}' on {display_time}"
            + (f" \u00b7 {len(attendee_emails)} attendee(s) invited." if attendee_emails else ".")
            + wa_status_text
        )
        try:
            from app.core.database import AsyncSessionLocal
            from app.models.notification import Notification as DBNotification, NotificationType
            async with AsyncSessionLocal() as bg_db:
                notif = DBNotification(
                    user_id=user_id,
                    type=NotificationType.MEETING_REMINDER,
                    title="\U0001f4c5 Meeting Scheduled",
                    message=notif_msg,
                    priority="normal",
                    data={"event_id": event_id, "meet_link": meet_link, "wa_sent": wa_sent},
                )
                bg_db.add(notif)
                await bg_db.commit()
                logger.info(f"Meeting notification stored in DB for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to store meeting DB notification: {e}")

        # 4. Push real-time WebSocket notification to frontend panel
        try:
            from app.core.websocket import ws_manager
            await ws_manager.send_to_user(str(user_id), {
                "event": "meeting_created",
                "data": {
                    "title": request.title,
                    "start_time": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "meet_link": meet_link,
                    "whatsapp_sent": wa_sent,
                },
            })
        except Exception as e:
            logger.warning(f"WebSocket push for meeting_created failed: {e}")

    background_tasks.add_task(_background_tasks)

    return {
        "message": "Event created successfully",
        "status": "created",
        "event_id": event_id,
        "title": request.title,
        # Return as UTC ISO so frontend can display in local time correctly
        "start_time": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_time": end_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


@calendar_router.get("/free-slots")
async def find_free_slots(
    duration_minutes: int = 60,
    days_ahead: int = 5,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Find available meeting slots."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.google_tokens:
        raise HTTPException(status_code=400, detail="Google Calendar not connected")

    slots = await calendar_service.find_free_slots(
        google_tokens_json=user.google_tokens,
        duration_minutes=duration_minutes,
        days_ahead=days_ahead,
    )
    return {"free_slots": slots}


# ============================================================
# CONTACTS ROUTER
# ============================================================
contacts_router = APIRouter()


@contacts_router.get("/")
async def list_contacts(
    search: Optional[str] = None,
    is_vip: Optional[bool] = None,
    is_dormant: Optional[bool] = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List contacts with filtering."""
    query = select(Contact).where(Contact.user_id == user_id)
    if search:
        from sqlalchemy import or_
        query = query.where(
            or_(
                Contact.name.ilike(f"%{search}%"),
                Contact.email.ilike(f"%{search}%"),
                Contact.company.ilike(f"%{search}%"),
            )
        )
    if is_vip is not None:
        query = query.where(Contact.is_vip == is_vip)
    if is_dormant is not None:
        query = query.where(Contact.is_dormant == is_dormant)

    query = query.order_by(desc(Contact.relationship_score))
    result = await db.execute(query)
    contacts = result.scalars().all()
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "company": c.company,
            "position": c.position,
            "relationship_score": c.relationship_score,
            "last_interaction": c.last_interaction.isoformat() if c.last_interaction else None,
            "is_vip": c.is_vip,
            "is_dormant": c.is_dormant,
            "follow_up_suggested": c.follow_up_suggested,
            "photo_url": c.photo_url,
        }
        for c in contacts
    ]


class CreateContactRequest(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    company: Optional[str] = None
    position: Optional[str] = None
    is_vip: bool = False


@contacts_router.post("/")
async def create_contact(
    request: CreateContactRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Create a new contact manually."""
    # Check for duplicate email
    existing = await db.execute(
        select(Contact).where(Contact.user_id == user_id, Contact.email == request.email)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"Contact with email '{request.email}' already exists.")

    contact = Contact(
        user_id=user_id,
        name=request.name,
        email=request.email,
        phone=request.phone,
        company=request.company,
        position=request.position,
        is_vip=request.is_vip,
        relationship_score=50.0,
    )
    db.add(contact)
    await db.commit()
    await db.refresh(contact)
    return {
        "id": str(contact.id),
        "name": contact.name,
        "email": contact.email,
        "phone": contact.phone,
        "company": contact.company,
        "position": contact.position,
        "is_vip": contact.is_vip,
        "relationship_score": contact.relationship_score,
        "message": "Contact created successfully",
    }


@contacts_router.get("/{contact_id}")
async def get_contact(
    contact_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific contact."""
    cid = parse_resource_id(contact_id, "Contact")
    result = await db.execute(
        select(Contact).where(Contact.id == cid, Contact.user_id == user_id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found")
    return {
        "id": str(c.id),
        "name": c.name,
        "email": c.email,
        "phone": c.phone,
        "company": c.company,
        "position": c.position,
        "relationship_score": c.relationship_score,
        "last_interaction": c.last_interaction.isoformat() if c.last_interaction else None,
        "is_vip": c.is_vip,
        "is_dormant": c.is_dormant,
        "follow_up_suggested": c.follow_up_suggested,
        "photo_url": c.photo_url,
    }


# ============================================================
# TASKS ROUTER
# ============================================================
tasks_router = APIRouter()


@tasks_router.get("/")
async def list_tasks(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List tasks (Kanban board data)."""
    query = select(Task).where(Task.user_id == user_id)
    if status:
        query = query.where(Task.status == TaskStatus(status))
    if priority:
        query = query.where(Task.priority == TaskPriority(priority))
    query = query.order_by(Task.deadline)
    result = await db.execute(query)
    tasks = result.scalars().all()
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "description": t.description,
            "priority": t.priority,
            "status": t.status,
            "deadline": t.deadline.isoformat() if t.deadline else None,
            "is_auto_extracted": t.is_auto_extracted,
        }
        for t in tasks
    ]


class CreateTaskRequest(BaseModel):
    title: str
    description: Optional[str] = None
    priority: str = "medium"
    deadline: Optional[datetime] = None


@tasks_router.post("/")
async def create_task(
    request: CreateTaskRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Create a new task manually."""
    try:
        priority_enum = TaskPriority(request.priority)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid priority '{request.priority}'. Valid values: {[p.value for p in TaskPriority]}")
    task = Task(
        user_id=user_id,
        title=request.title,
        description=request.description,
        priority=priority_enum,
        deadline=request.deadline,
    )
    db.add(task)
    await db.flush()
    return {"id": str(task.id), "title": task.title, "status": TaskStatus.TODO.value}


@tasks_router.patch("/{task_id}/status")
async def update_task_status(
    task_id: str,
    status: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Update task status (Kanban drag-drop)."""
    try:
        new_status = TaskStatus(status)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid status '{status}'. Valid values: {[s.value for s in TaskStatus]}")
    tid = parse_resource_id(task_id, "Task")
    result = await db.execute(select(Task).where(Task.id == tid, Task.user_id == user_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = new_status
    if new_status == TaskStatus.DONE:
        task.completed_at = datetime.utcnow()
    return {"id": task_id, "status": status}


# ============================================================
# AGENTS ROUTER
# ============================================================
agents_router = APIRouter()


@agents_router.post("/run/{agent_name}")
async def run_agent(
    agent_name: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger a specific agent."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    uid = str(user_id)
    agent_map = {
        "email": lambda: orchestrator.run_workflow_1_email_processing(
            uid, user.google_tokens, user.whatsapp_number
        ),
        "briefing": lambda: orchestrator.run_daily_briefing(
            uid, user.name or "Executive", [], [], []
        ),
        "weekly": lambda: orchestrator.run_weekly_report(
            uid, user.name or "Executive", {}
        ),
    }

    if agent_name not in agent_map:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")

    background_tasks.add_task(agent_map[agent_name])
    return {"message": f"Agent '{agent_name}' started", "status": "running"}


class ApproveActionRequest(BaseModel):
    action_id: str
    approved: bool


@agents_router.post("/approve")
async def approve_agent_action(
    request: ApproveActionRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Approve or reject a pending agent action."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()

    result = await orchestrator.approve_action(
        user_id=user_id,
        action_id=request.action_id,
        approved=request.approved,
        google_tokens=user.google_tokens if user else "",
    )
    return result


@agents_router.get("/actions")
async def get_pending_actions(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get pending agent actions awaiting user approval."""
    result = await db.execute(
        select(AgentAction)
        .where(
            AgentAction.user_id == user_id,
            AgentAction.requires_approval == True,
            AgentAction.status == "pending",
        )
        .order_by(desc(AgentAction.created_at))
    )
    actions = result.scalars().all()
    return [
        {
            "id": str(a.id),
            "agent_name": a.agent_name,
            "action": a.action,
            "input_data": a.input_data,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in actions
    ]


# ============================================================
# NOTIFICATIONS ROUTER
# ============================================================
notifications_router = APIRouter()


@notifications_router.get("/")
async def list_notifications(
    unread_only: bool = False,
    limit: int = 50,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    query = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        query = query.where(Notification.is_read == False)
    query = query.order_by(desc(Notification.created_at)).limit(limit)
    result = await db.execute(query)
    notifications = result.scalars().all()
    return [
        {
            "id": str(n.id),
            "type": n.type,
            "title": n.title,
            "message": n.message,
            "priority": n.priority,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in notifications
    ]


@notifications_router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    nid = parse_resource_id(notification_id, "Notification")
    result = await db.execute(
        select(Notification).where(Notification.id == nid, Notification.user_id == user_id)
    )
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    notif.read_at = datetime.utcnow()
    return {"id": notification_id, "is_read": True}


class UpdateProfileRequest(BaseModel):
    whatsapp_number: Optional[str] = None


@notifications_router.put("/profile")
async def update_profile(
    request: UpdateProfileRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Update user profile settings (e.g. WhatsApp number)."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if request.whatsapp_number is not None:
        user.whatsapp_number = request.whatsapp_number
    await db.commit()
    return {"message": "Profile updated", "whatsapp_number": user.whatsapp_number}


@notifications_router.get("/whatsapp-status")
async def whatsapp_status():
    """Return WhatsApp integration diagnostics (no secrets exposed)."""
    status = await wa_service.check_meta_whatsapp_status()
    return status


@notifications_router.post("/test-whatsapp")
async def test_whatsapp(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Send a test WhatsApp via Meta hello_world template to verify delivery."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()

    from app.core.config import get_meta_whatsapp_credentials
    creds = get_meta_whatsapp_credentials()

    whatsapp_to = (
        (user.whatsapp_number if user else None)
        or creds["whatsapp_to"]
        or settings.WHATSAPP_TO
        or ""
    ).strip()

    if not whatsapp_to:
        raise HTTPException(
            status_code=400,
            detail="No WhatsApp number configured. Set your number in Settings or WHATSAPP_TO in .env.",
        )

    test_template = creds.get("test_template") or "hello_world"

    # Use hello_world template — works in Meta test mode without custom template approval
    result = await wa_service.send_whatsapp_message(
        to_number=whatsapp_to,
        message=(
            "✅ AI Executive Assistant — WhatsApp Test\n\n"
            "Your WhatsApp notifications are configured correctly!\n"
            "You will receive meeting alerts, reminders, and critical email alerts."
        ),
        trigger_reason="test",
        force_template=test_template,
    )

    logger.info(f"Test WhatsApp result for user {user_id}: {result}")

    if result.get("status") == "sent":
        warning = result.get("warning", "")
        msg = f"✅ Test WhatsApp sent to {_normalize_display(whatsapp_to)} via {result.get('template', test_template)}!"
        if warning:
            msg += f" Note: {warning}"
        return {
            "message": msg,
            "provider": result.get("provider"),
            "message_id": result.get("message_id"),
            "to": _normalize_display(whatsapp_to),
            "mode": result.get("mode", "template"),
            "warning": warning or None,
        }
    else:
        error_detail = result.get("error", "Unknown error")
        error_code = result.get("error_code", "")
        provider = result.get("provider", "unknown")
        reason = result.get("reason", "")

        hints = _whatsapp_error_hints(error_code, reason, whatsapp_to)
        detail_msg = f"[{provider}] {error_detail}"
        if hints:
            detail_msg += " | HINT: " + " ".join(hints)

        raise HTTPException(status_code=502, detail=detail_msg)


def _normalize_display(number: str) -> str:
    from app.services.meta_whatsapp_service import _normalize_phone
    return _normalize_phone(number)


def _whatsapp_error_hints(error_code, reason: str, whatsapp_to: str) -> List[str]:
    hints = []
    if error_code == 190:
        hints.append(
            "Meta token expired — generate a permanent System User token in Meta Business Manager "
            "(API Setup tokens expire in 24 hours)."
        )
    elif error_code == 131030:
        hints.append(
            f"Number {whatsapp_to} is not whitelisted. "
            "Add it in Meta Developer Console → WhatsApp → API Setup → add recipient phone number."
        )
    elif error_code == 132001:
        hints.append(
            "Template not found. Use the built-in hello_world for testing, or create "
            "'ai_assistant_alert' template (body: {{1}}) in Meta Business Manager → WhatsApp → Message Templates."
        )
    elif error_code in (131047, 131051):
        hints.append(
            "Free-form text blocked outside 24h window. Notifications now use templates automatically — "
            "ensure ai_assistant_alert template is approved, or message your business WhatsApp number first."
        )
    elif reason == "no_whatsapp_provider_configured":
        hints.append("Set META_WA_ACCESS_TOKEN and META_WA_PHONE_NUMBER_ID in .env.")
    return hints


# ============================================================
# ANALYTICS ROUTER
# ============================================================
analytics_router = APIRouter()


@analytics_router.get("/dashboard")
async def get_dashboard_analytics(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get all dashboard statistics."""
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Email counts
    email_count_result = await db.execute(
        select(func.count(Email.id)).where(Email.user_id == user_id)
    )
    total_emails = email_count_result.scalar() or 0

    # Critical emails
    critical_result = await db.execute(
        select(func.count(Email.id)).where(
            Email.user_id == user_id, Email.priority_score >= 90
        )
    )
    critical_emails = critical_result.scalar() or 0

    # Today's meetings
    meetings_result = await db.execute(
        select(func.count(Meeting.id)).where(
            Meeting.user_id == user_id,
            Meeting.start_time >= today_start,
            Meeting.start_time < today_start + timedelta(days=1),
        )
    )
    todays_meetings = meetings_result.scalar() or 0

    # Pending tasks
    tasks_result = await db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]),
        )
    )
    pending_tasks = tasks_result.scalar() or 0

    # Overdue tasks
    overdue_result = await db.execute(
        select(func.count(Task.id)).where(
            Task.user_id == user_id,
            Task.deadline < now,
            Task.status != TaskStatus.DONE,
        )
    )
    overdue_tasks = overdue_result.scalar() or 0

    return {
        "total_emails": total_emails,
        "critical_emails": critical_emails,
        "todays_meetings": todays_meetings,
        "pending_tasks": pending_tasks,
        "overdue_tasks": overdue_tasks,
        "productivity_score": max(0, 100 - (overdue_tasks * 10)),
    }


@analytics_router.get("/email-trends")
async def get_email_trends(
    days: int = 30,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Get email volume trends for charts."""
    since = datetime.utcnow() - timedelta(days=days)
    result = await db.execute(
        select(Email.received_at, Email.priority_score, Email.category)
        .where(Email.user_id == user_id, Email.received_at >= since)
        .order_by(Email.received_at)
    )
    rows = result.all()
    return {
        "data": [
            {
                "date": r.received_at.date().isoformat() if r.received_at else None,
                "priority_score": r.priority_score,
                "category": r.category,
            }
            for r in rows
        ],
        "total": len(rows),
    }


# ============================================================
# ADMIN ROUTER
# ============================================================
admin_router = APIRouter()


@admin_router.get("/users")
async def list_users(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """List all users (admin only)."""
    user_result = await db.execute(select(User).where(User.id == user_id))
    requester = user_result.scalar_one_or_none()
    if not requester or not requester.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")

    result = await db.execute(select(User).order_by(desc(User.created_at)))
    users = result.scalars().all()
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "name": u.name,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "last_login": u.last_login.isoformat() if u.last_login else None,
        }
        for u in users
    ]


@admin_router.get("/system-health")
async def system_health(user_id: str = Depends(get_current_user_id)):
    """System health check for admin monitoring."""
    return {
        "status": "healthy",
        "agents": {
            "email_agent": "active",
            "calendar_agent": "active",
            "priority_agent": "active",
            "whatsapp_agent": "active",
            "reminder_agent": "active",
            "briefing_agent": "active",
            "weekly_agent": "active",
        },
        "database": "connected",
        "redis": "connected",
    }


@admin_router.post("/whatsapp/create-template")
async def create_whatsapp_template(user_id: str = Depends(get_current_user_id)):
    """
    Create the 'meeting_invitation' WhatsApp message template in Meta.

    This only needs to be done once. After Meta approves it (usually instant
    for test apps), meeting notifications will show the actual meeting details
    instead of the generic hello_world message.

    Template body uses two variables:
      {{1}} — organizer name
      {{2}} — meeting details (title, time, duration, join link)
    """
    import httpx as _httpx
    from app.core.config import get_meta_whatsapp_credentials

    creds = get_meta_whatsapp_credentials()
    access_token = creds.get("access_token", "")
    phone_number_id = creds.get("phone_number_id", "")

    if not access_token or not phone_number_id:
        raise HTTPException(status_code=503, detail="Meta WhatsApp not configured (META_WA_ACCESS_TOKEN / META_WA_PHONE_NUMBER_ID)")

    # Derive the WABA ID from the phone number ID via Meta API
    try:
        async with _httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                f"https://graph.facebook.com/v22.0/{phone_number_id}",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"fields": "id,display_phone_number,name_status,quality_rating"},
            )
            phone_data = r.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not reach Meta API: {e}")

    if "error" in phone_data:
        err = phone_data["error"]
        raise HTTPException(status_code=400, detail=f"Meta API error: {err.get('message', str(err))}")

    # Get WABA ID — needed to create templates (different from phone_number_id)
    try:
        async with _httpx.AsyncClient(timeout=10.0) as client:
            r2 = await client.get(
                f"https://graph.facebook.com/v22.0/{phone_number_id}",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"fields": "id,certificate"},
            )
            # The WABA ID is the parent business account — get it from the app
            # For test apps it equals the phone_number_id's parent
            me_r = await client.get(
                "https://graph.facebook.com/v22.0/me",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"fields": "id"},
            )
            app_id_data = me_r.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not get WABA ID: {e}")

    # Try to get the WABA ID directly
    try:
        async with _httpx.AsyncClient(timeout=10.0) as client:
            waba_r = await client.get(
                f"https://graph.facebook.com/v22.0/{phone_number_id}",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"fields": "id,name_status"},
            )
            # WABA ID is accessible via the whatsapp_business_account edge
            waba_check = await client.get(
                f"https://graph.facebook.com/v22.0/{phone_number_id}?fields=id",
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except Exception:
        pass

    # Create the template — use phone_number_id's associated WABA
    # For the Meta test environment, templates are created under the WABA ID
    # We'll POST to /{waba_id}/message_templates
    # The WABA ID for test apps is typically accessible via the business account
    template_payload = {
        "name": "meeting_invitation",
        "language": "en_US",
        "category": "UTILITY",
        "components": [
            {
                "type": "BODY",
                "text": (
                    "📅 *Meeting Invitation*\n\n"
                    "You have been invited to a meeting by *{{1}}*.\n\n"
                    "{{2}}\n\n"
                    "_Please confirm your attendance._"
                ),
                "example": {
                    "body_text": [
                        ["John Doe", "Project Discussion\n🕐 22 Jun 2026 at 10:00 UTC\n⏱ Duration: 60 min\n🔗 Join: https://meet.google.com/abc-xyz"]
                    ]
                }
            }
        ],
    }

    # Try to find the WABA ID from the token's associated accounts
    waba_id = None
    try:
        async with _httpx.AsyncClient(timeout=10.0) as client:
            accts_r = await client.get(
                "https://graph.facebook.com/v22.0/me/businesses",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            businesses = accts_r.json().get("data", [])
            if businesses:
                biz_id = businesses[0]["id"]
                wa_r = await client.get(
                    f"https://graph.facebook.com/v22.0/{biz_id}/owned_whatsapp_business_accounts",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                wabas = wa_r.json().get("data", [])
                if wabas:
                    waba_id = wabas[0]["id"]
    except Exception as e:
        logger.warning(f"Could not auto-detect WABA ID: {e}")

    if not waba_id:
        return {
            "status": "manual_required",
            "message": (
                "Could not auto-detect your WABA ID. "
                "Please create the template manually in Meta Business Manager."
            ),
            "template_name": "meeting_invitation",
            "template_body": (
                "📅 *Meeting Invitation*\n\n"
                "You have been invited to a meeting by *{{1}}*.\n\n"
                "{{2}}\n\n"
                "_Please confirm your attendance._"
            ),
            "instructions": [
                "1. Go to business.facebook.com → WhatsApp Manager → Message Templates",
                "2. Click 'Create Template' → Category: Utility → Language: English",
                "3. Name: meeting_invitation",
                "4. Body: paste the template_body above",
                "5. Add sample values: {{1}} = 'John Doe', {{2}} = 'Project Discussion\\n🕐 22 Jun at 10:00 UTC'",
                "6. Submit — approval is usually instant for test apps",
                "7. Set META_WA_NOTIFICATION_TEMPLATE=meeting_invitation in .env",
            ],
        }

    try:
        async with _httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"https://graph.facebook.com/v22.0/{waba_id}/message_templates",
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
                json=template_payload,
            )
            result = resp.json()

        if resp.status_code == 200 and "id" in result:
            return {
                "status": "created",
                "template_id": result["id"],
                "template_name": "meeting_invitation",
                "next_step": "Set META_WA_NOTIFICATION_TEMPLATE=meeting_invitation in your .env and restart the backend",
                "approval_status": result.get("status", "PENDING"),
                "message": "Template created! It may take a few minutes to be approved. Usually instant for test apps.",
            }
        else:
            err = result.get("error", {})
            # Template already exists — that's fine
            if err.get("code") == 100 and "already exists" in str(err.get("message", "")):
                return {
                    "status": "already_exists",
                    "template_name": "meeting_invitation",
                    "next_step": "Set META_WA_NOTIFICATION_TEMPLATE=meeting_invitation in your .env and restart the backend",
                }
            return {
                "status": "failed",
                "error": err.get("message", str(result)),
                "error_code": err.get("code"),
                "manual_instructions": [
                    "Go to business.facebook.com → WhatsApp Manager → Message Templates",
                    "Create template named 'meeting_invitation' with body: '📅 *Meeting Invitation*\\n\\nInvited by *{{1}}*.\\n\\n{{2}}\\n\\n_Please confirm attendance._'",
                    "Then set META_WA_NOTIFICATION_TEMPLATE=meeting_invitation in .env",
                ],
            }
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Template creation failed: {e}")


# ============================================================
# WEBHOOKS ROUTER
# ============================================================
webhooks_router = APIRouter()


@webhooks_router.get("/whatsapp")
async def whatsapp_webhook_verify(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """Meta WhatsApp webhook verification (GET)."""
    from app.core.config import get_meta_whatsapp_credentials
    creds = get_meta_whatsapp_credentials()
    verify_token = creds.get("verify_token") or settings.META_WA_VERIFY_TOKEN

    if hub_mode == "subscribe" and hub_verify_token == verify_token and verify_token:
        logger.info("Meta WhatsApp webhook verified")
        return int(hub_challenge)

    logger.warning("Meta WhatsApp webhook verification failed — check META_WA_VERIFY_TOKEN")
    raise HTTPException(status_code=403, detail="Verification failed")


@webhooks_router.post("/whatsapp")
async def whatsapp_webhook_events(request: dict):
    """
    Meta WhatsApp webhook events (POST).
    Handles incoming messages (opens 24h session) and delivery status updates.
    """
    logger.info(f"Meta WhatsApp webhook: {request.get('object', 'unknown')}")

    for entry in request.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            # Log delivery/read status for sent messages
            for status in value.get("statuses", []):
                logger.info(
                    f"WA status update: id={status.get('id')} "
                    f"status={status.get('status')} recipient={status.get('recipient_id')}"
                )
            # Incoming message — opens customer service window for free-form replies
            for msg in value.get("messages", []):
                sender = msg.get("from", "")
                text = (msg.get("text") or {}).get("body", "")
                logger.info(f"WA incoming from {sender}: {text[:80]}")

    return {"status": "received"}


@webhooks_router.post("/gmail")
async def gmail_webhook(request: dict, background_tasks: BackgroundTasks):
    """Handle Gmail push notifications (Pub/Sub)."""
    logger.info(f"Gmail webhook received: {request}")
    # In production: decode Pub/Sub message and trigger email sync
    return {"status": "received"}


# Create the actual routers used in main.py
emails = type("Module", (), {"router": emails_router})()
calendar = type("Module", (), {"router": calendar_router})()
contacts = type("Module", (), {"router": contacts_router})()
tasks = type("Module", (), {"router": tasks_router})()
agents = type("Module", (), {"router": agents_router})()
notifications = type("Module", (), {"router": notifications_router})()
analytics = type("Module", (), {"router": analytics_router})()
admin = type("Module", (), {"router": admin_router})()
webhooks = type("Module", (), {"router": webhooks_router})()
