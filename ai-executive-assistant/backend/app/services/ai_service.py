try:
    from google import genai as _genai_new
    _USE_NEW_SDK = True
except ImportError:
    import google.generativeai as _genai_old  # type: ignore
    _USE_NEW_SDK = False

from openai import AsyncOpenAI
from app.core.config import settings
from typing import Optional, List, Dict, Any
import logging
import json
import asyncio

logger = logging.getLogger(__name__)

# Configure AI clients
if _USE_NEW_SDK:
    _genai_client = _genai_new.Client(api_key=settings.GEMINI_API_KEY) if settings.GEMINI_API_KEY else None
else:
    import google.generativeai as genai  # type: ignore
    if settings.GEMINI_API_KEY:
        genai.configure(api_key=settings.GEMINI_API_KEY)
    _genai_client = None

openai_client: Optional[AsyncOpenAI] = None
if settings.OPENAI_API_KEY:
    openai_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


async def call_gemini(
    prompt: str,
    model: Optional[str] = None,
    json_response: bool = False,
    temperature: float = 0.3,
    system_instruction: Optional[str] = None,
) -> str:
    """Call Gemini API with automatic fallback between new and old SDK."""
    target_model = model or settings.PRIMARY_AI_MODEL

    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not configured")

    try:
        if _USE_NEW_SDK and _genai_client:
            config_kwargs: Dict[str, Any] = {"temperature": temperature}
            if json_response:
                config_kwargs["response_mime_type"] = "application/json"
            if system_instruction:
                config_kwargs["system_instruction"] = system_instruction
            from google.genai import types as _gtypes

            def _sync_call_primary():
                return _genai_client.models.generate_content(
                    model=target_model,
                    contents=prompt,
                    config=_gtypes.GenerateContentConfig(**config_kwargs),
                )

            response = await asyncio.to_thread(_sync_call_primary)
            return response.text or ""
        else:
            model_instance = genai.GenerativeModel(  # type: ignore
                target_model,
                system_instruction=system_instruction or "You are an intelligent executive assistant AI.",
            )
            generation_config = genai.GenerationConfig(  # type: ignore
                temperature=temperature,
                response_mime_type="application/json" if json_response else "text/plain",
            )

            def _sync_call_old():
                return model_instance.generate_content(prompt, generation_config=generation_config)

            response = await asyncio.to_thread(_sync_call_old)
            return response.text
    except Exception as e:
        logger.error(f"Gemini {target_model} error: {e}, trying fallback model")
        try:
            if _USE_NEW_SDK and _genai_client:
                from google.genai import types as _gtypes

                def _sync_call_fallback():
                    return _genai_client.models.generate_content(
                        model=settings.FALLBACK_AI_MODEL,
                        contents=prompt,
                    )

                response = await asyncio.to_thread(_sync_call_fallback)
                return response.text or ""
            else:
                fallback = genai.GenerativeModel(settings.FALLBACK_AI_MODEL)  # type: ignore

                def _sync_fallback_old():
                    return fallback.generate_content(prompt)

                response = await asyncio.to_thread(_sync_fallback_old)
                return response.text
        except Exception as e2:
            logger.error(f"Gemini fallback error: {e2}")
            raise


async def call_ai(
    prompt: str,
    json_response: bool = False,
    temperature: float = 0.3,
    system_instruction: Optional[str] = None,
) -> str:
    """
    Unified AI caller: tries Gemini first, then falls back to OpenAI.
    Use this for all email intelligence tasks so scoring always works
    even if the Gemini API key is invalid or quota is exhausted.
    """
    # Try Gemini first
    if settings.GEMINI_API_KEY and _genai_client:
        try:
            result = await call_gemini(
                prompt,
                json_response=json_response,
                temperature=temperature,
                system_instruction=system_instruction,
            )
            if result and result.strip():
                return result
        except Exception as gemini_err:
            logger.warning(f"Gemini failed ({type(gemini_err).__name__}: {gemini_err}), trying OpenAI...")

    # Fall back to OpenAI
    if openai_client:
        try:
            logger.info("Using OpenAI as fallback for AI call")
            return await call_openai(prompt, json_response=json_response)
        except Exception as openai_err:
            logger.error(f"OpenAI fallback also failed: {openai_err}")
            raise RuntimeError(f"All AI providers failed. Gemini and OpenAI both unavailable.") from openai_err

    raise RuntimeError("No AI provider available — configure GEMINI_API_KEY or OPENAI_API_KEY")


async def call_openai(prompt: str, model: Optional[str] = None, json_response: bool = False) -> str:
    """Call OpenAI API as alternative to Gemini."""
    if not openai_client:
        raise ValueError("OpenAI API key not configured")
    target_model = model or settings.OPENAI_MODEL
    messages = [
        {"role": "system", "content": "You are an intelligent executive assistant AI."},
        {"role": "user", "content": prompt},
    ]
    response_format = {"type": "json_object"} if json_response else {"type": "text"}
    response = await openai_client.chat.completions.create(
        model=target_model,
        messages=messages,
        temperature=0.3,
        response_format=response_format,
    )
    return response.choices[0].message.content


async def summarize_email(subject: str, body: str, sender: str) -> Dict[str, Any]:
    """Generate one-line, detailed summary, and action items for an email."""
    prompt = f"""Analyze this email and return a JSON response.

From: {sender}
Subject: {subject}
Body: {body[:3000]}

Return JSON with:
{{
  "one_line": "One sentence summary",
  "detailed": "2-3 paragraph detailed summary",
  "action_items": ["action 1", "action 2"],
  "extracted_deadlines": ["deadline 1"],
  "meeting_request_detected": true/false,
  "sentiment": "positive|negative|neutral|urgent|frustrated"
}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        return json.loads(result)
    except Exception as e:
        logger.error(f"Email summarization error: {e}")
        return {
            "one_line": f"Email from {sender}: {subject}",
            "detailed": body[:200],
            "action_items": [],
            "extracted_deadlines": [],
            "meeting_request_detected": False,
            "sentiment": "neutral",
        }


def _rule_based_priority_score(subject: str, sender: str, body_snippet: str) -> float:
    """
    Fast rule-based fallback priority scorer.
    Used when the AI API call fails so emails aren't all stuck at 50.
    Returns a score 0-100.
    """
    text = f"{subject} {body_snippet}".lower()
    sender_lower = sender.lower()

    # ── Sender classification ──────────────────────────────────────
    automated_patterns = [
        "noreply", "no-reply", "donotreply", "do-not-reply",
        "mailer", "newsletter", "notifications@", "alerts@",
        "support@", "info@", "news@", "updates@", "promo@",
        "marketing@", "offers@", "deals@", "hello@",
    ]
    no_reply_sender = any(x in sender_lower for x in automated_patterns)
    likely_human = "@" in sender and not no_reply_sender and "." in sender_lower.split("@")[-1]

    # ── Keyword tiers ──────────────────────────────────────────────
    spam_keywords = [
        "click here", "buy now", "limited time", "100% free", "make money",
        "work from home", "earn extra", "you've won", "lottery", "prize",
        "congratulations you", "claim your", "verify your account",
    ]
    promo_keywords = [
        "unsubscribe", "newsletter", "marketing", "promotion", "offer",
        "sale", "discount", "coupon", "deal", "black friday", "clearance",
        "new arrivals", "flash sale", "shop now", "opt out",
    ]
    critical_keywords = [
        "urgent", "asap", "critical", "emergency", "immediate action",
        "security alert", "breach", "hacked", "account compromised",
        "deadline today", "final notice", "legal action", "lawsuit",
        "server down", "outage", "production issue", "p0", "p1",
        "ceo", "cto", "board", "executive team",
    ]
    high_keywords = [
        "deadline", "action required", "important", "please respond",
        "follow up", "meeting request", "invoice", "payment due",
        "contract", "proposal", "offer letter", "budget approval",
        "client", "customer complaint", "escalation", "overdue",
        "quarterly", "q4", "q3", "q2", "q1", "annual report",
        "job offer", "interview", "signing", "nda",
    ]
    low_keywords = [
        "fyi", "for your information", "heads up", "just wanted to share",
        "weekly digest", "monthly report", "automated report", "summary",
        "system notification", "reminder", "event reminder", "no reply needed",
        "do not reply", "auto-generated",
    ]

    # ── Score computation ──────────────────────────────────────────
    # Spam / phishing
    if any(k in text for k in spam_keywords):
        return 5.0

    # Automated no-reply senders
    if no_reply_sender:
        # Promo from no-reply
        if any(k in text for k in promo_keywords):
            return 5.0
        # Automated report / digest
        if any(k in text for k in low_keywords):
            return 12.0
        # Generic automated notification (alerts, support tickets, CI/CD, etc.)
        return 18.0

    # Promo keywords even from real-looking senders (e.g. "sales@company.com")
    if any(k in text for k in promo_keywords):
        return 10.0

    # Critical urgency
    if any(k in text for k in critical_keywords):
        return 88.0

    # High priority indicators
    if any(k in text for k in high_keywords):
        return 72.0

    # Low-value FYI from human sender
    if any(k in text for k in low_keywords):
        if likely_human:
            return 30.0
        return 15.0

    # Unknown email from a real-looking person — medium
    if likely_human:
        return 50.0

    # Unknown automated email
    return 20.0


def score_to_category(score: float) -> str:
    """
    Single source of truth: derive category string from numeric priority score.
    This ensures category and priority_score can NEVER contradict each other.

    Score ranges (matches PriorityBadge in the frontend):
        90–100 → critical
        70–89  → high_priority
        40–69  → medium_priority
        10–39  → low_priority
        0–9    → spam (promotions treated same on the score scale)
    """
    if score >= 90:
        return "critical"
    if score >= 70:
        return "high_priority"
    if score >= 40:
        return "medium_priority"
    if score >= 10:
        return "low_priority"
    return "spam"


async def calculate_priority_score(
    subject: str,
    sender: str,
    body_snippet: str,
    sender_interaction_count: int = 0,
    keywords: Optional[List[str]] = None,
) -> float:
    """Calculate email priority score 0-100 using AI with rule-based fallback."""
    prompt = f"""You are an email priority classifier for a busy executive. Score the email below on a scale of 0-100.

SCORING GUIDE (you MUST respect these ranges):
- 90-100 = CRITICAL: Emergencies, legal issues, CEO/C-suite direct contact, security alerts, system-down alerts
- 70-89  = HIGH: Client emails needing response, board member messages, deadlines within 24-48h, invoices/contracts
- 40-69  = MEDIUM: Internal team updates, colleague questions, meetings scheduled further out, follow-ups
- 10-39  = LOW: FYI-only updates, automated reports, low-urgency informational emails from known humans
- 0-9    = SPAM/PROMO: Newsletters, marketing, promotions, no-reply automated emails, unsubscribe content

KEY SIGNALS TO WEIGHT:
1. Sender: Is it a real person ({sender_interaction_count} past interactions) or automated/newsletter?
2. Subject line urgency: Words like "urgent", "ASAP", "deadline", "action required" → push score up
3. Body: Does it ask a direct question or expect a reply? → higher score
4. Is it a meeting request or contract/payment related? → score >= 70
5. Contains unsubscribe link, marketing language, or is clearly promotional? → score <= 9

EMAIL TO SCORE:
From: {sender}
Subject: {subject}
Body Snippet: {body_snippet[:600]}

Respond ONLY with JSON in this exact format:
{{"score": <integer 0-100>, "tier": "critical|high|medium|low|spam", "reason": "<one sentence explanation>"}}"""

    try:
        result = await call_ai(prompt, json_response=True)
        # Strip markdown code fences if the model wrapped the JSON
        clean = result.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:]
        data = json.loads(clean)
        score = float(data.get("score", 50))
        logger.info(f"[AI] Priority score for '{subject[:40]}': {score} [{data.get('tier','?')}] — {data.get('reason', '')}")
        return max(0.0, min(100.0, score))
    except Exception as e:
        logger.error(f"Priority scoring error for '{subject[:40]}': {e} — using rule-based fallback", exc_info=True)
        fallback = _rule_based_priority_score(subject, sender, body_snippet)
        logger.info(f"[Rule-based] Fallback score for '{subject[:40]}': {fallback}")
        return fallback


async def generate_reply_suggestions(subject: str, body: str, sender: str) -> Dict[str, str]:
    """Generate formal, casual, and executive reply suggestions."""
    prompt = f"""Generate three reply options for this email.

From: {sender}
Subject: {subject}
Body: {body[:2000]}

Return JSON:
{{
  "formal": "Professional, formal reply...",
  "casual": "Friendly, casual reply...",
  "executive": "Brief, decisive executive reply (2-3 sentences max)"
}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        return json.loads(result)
    except Exception as e:
        logger.error(f"Reply generation error: {e}")
        return {"formal": "", "casual": "", "executive": ""}


async def extract_tasks_from_email(subject: str, body: str, sender: str) -> List[Dict]:
    """Extract actionable tasks from an email."""
    prompt = f"""Extract all actionable tasks from this email.

From: {sender}
Subject: {subject}
Body: {body[:2000]}

Return JSON array:
[
  {{
    "title": "Send the quarterly report",
    "deadline": "2024-01-15T17:00:00" or null,
    "priority": "high|medium|low",
    "description": "Additional context"
  }}
]
Return empty array [] if no tasks found."""
    try:
        result = await call_gemini(prompt, json_response=True)
        tasks = json.loads(result)
        return tasks if isinstance(tasks, list) else []
    except Exception as e:
        logger.error(f"Task extraction error: {e}")
        return []


async def generate_daily_briefing(
    emails: List[Dict],
    meetings: List[Dict],
    tasks: List[Dict],
    user_name: str,
) -> str:
    """Generate a morning daily briefing."""
    prompt = f"""Generate a professional morning briefing for {user_name}.

Today's Data:
Important Emails ({len(emails)}): {json.dumps(emails[:5], default=str)}
Today's Meetings ({len(meetings)}): {json.dumps(meetings, default=str)}
Pending Tasks ({len(tasks)}): {json.dumps(tasks[:10], default=str)}

Create a concise, actionable morning briefing in markdown format covering:
1. 📧 Key emails needing attention
2. 📅 Today's schedule  
3. ✅ Priority tasks
4. 💡 AI suggestions for the day

Keep it focused and executive-friendly."""
    return await call_gemini(prompt, temperature=0.4)


async def generate_weekly_report(
    meetings_attended: int,
    emails_received: int,
    emails_sent: int,
    tasks_completed: int,
    tasks_pending: int,
    avg_response_time_hours: float,
    top_contacts: List[str],
    user_name: str,
) -> str:
    """Generate a weekly intelligence report."""
    prompt = f"""Generate a comprehensive weekly intelligence report for {user_name}.

Week Summary:
- Meetings attended: {meetings_attended}
- Emails received: {emails_received}
- Emails sent: {emails_sent}
- Tasks completed: {tasks_completed}
- Tasks pending: {tasks_pending}
- Average email response time: {avg_response_time_hours:.1f} hours
- Top contacts this week: {', '.join(top_contacts[:5])}

Generate a detailed report in markdown with:
1. 📊 Productivity Score (0-100 with explanation)
2. 📈 Week Highlights
3. ⚠️ Missed Opportunities
4. 🎯 Next Week Recommendations
5. 📉 Areas for Improvement"""
    return await call_gemini(prompt, temperature=0.5)


def _rule_based_category(subject: str, body_snippet: str, sender: str) -> str:
    """Fast rule-based fallback category classifier."""
    text = f"{subject} {body_snippet}".lower()
    sender_lower = sender.lower()

    automated_patterns = [
        "noreply", "no-reply", "donotreply", "do-not-reply",
        "mailer", "newsletter", "notifications@", "alerts@",
        "support@", "info@", "news@", "updates@", "promo@",
        "marketing@", "offers@", "deals@",
    ]
    no_reply = any(x in sender_lower for x in automated_patterns)

    spam_words = ["click here", "buy now", "limited time", "free money", "work from home", "lottery", "prize", "you've won"]
    promo_words = ["unsubscribe", "newsletter", "marketing", "promotion", "offer", "sale", "discount", "coupon", "deal", "shop now", "opt out"]
    critical_words = ["urgent", "asap", "critical", "emergency", "immediate action", "security alert", "breach", "server down", "outage", "p0", "p1"]
    high_words = ["deadline", "action required", "please respond", "invoice", "payment", "contract", "meeting request", "follow up", "client", "escalation", "overdue"]

    if any(w in text for w in spam_words):
        return "spam"
    if no_reply:
        if any(w in text for w in promo_words):
            return "spam"
        return "low_priority"
    if any(w in text for w in promo_words):
        return "promotions"
    if any(w in text for w in critical_words):
        return "critical"
    if any(w in text for w in high_words):
        return "high_priority"
    if "@" in sender and not no_reply:
        return "medium_priority"
    return "low_priority"


async def classify_email_category(subject: str, body_snippet: str, sender: str) -> str:
    """Classify email into category using AI with rule-based fallback."""
    prompt = f"""Classify this email into exactly one of the categories below. Be strict and accurate.

From: {sender}
Subject: {subject}
Body Snippet: {body_snippet[:400]}

CATEGORY DEFINITIONS:
- critical       → Emergencies, security alerts, legal notices, CEO/C-suite urgent direct message
- high_priority  → Client emails, invoices, deadlines, contracts, meeting requests, direct questions needing today's reply
- medium_priority → Internal team updates, colleague discussions, scheduled meetings, FYI that still needs a reply later
- low_priority   → Automated reports, informational updates, no reply expected from a real human
- promotions     → Marketing emails, newsletters, offers, sales, discounts — contains unsubscribe link
- spam           → Unsolicited commercial email, scams, phishing attempts

IMPORTANT: If the sender looks automated (noreply, newsletter, mailer) or the email contains "unsubscribe", classify as promotions or spam — NOT medium_priority.

Return JSON ONLY: {{"category": "<one of the 6 categories above>", "confidence": <0.0-1.0>}}"""
    try:
        result = await call_ai(prompt, json_response=True)
        # Strip markdown code fences if model wrapped JSON
        clean = result.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:]
        data = json.loads(clean)
        category = data.get("category", "").strip().lower()
        valid_categories = {"critical", "high_priority", "medium_priority", "low_priority", "promotions", "spam"}
        if category not in valid_categories:
            logger.warning(f"AI returned invalid category '{category}' for '{subject[:40]}' — using rule-based fallback")
            return _rule_based_category(subject, body_snippet, sender)
        logger.info(f"[AI] Classified '{subject[:40]}' as {category} (confidence: {data.get('confidence', '?')})")
        return category
    except Exception as e:
        logger.error(f"Classification error for '{subject[:40]}': {e} — using rule-based fallback", exc_info=True)
        return _rule_based_category(subject, body_snippet, sender)


async def detect_meeting_request(subject: str, body: str) -> Dict[str, Any]:
    """Detect if email contains a meeting request."""
    prompt = f"""Analyze if this email contains a meeting request.

Subject: {subject}
Body: {body[:1500]}

Return JSON:
{{
  "is_meeting_request": true/false,
  "proposed_times": ["tomorrow at 3 PM", "next Monday at 10 AM"],
  "duration_minutes": 60,
  "meeting_topic": "Q4 Planning Discussion",
  "attendees_mentioned": ["john@example.com"]
}}"""
    try:
        result = await call_gemini(prompt, json_response=True)
        return json.loads(result)
    except Exception:
        return {"is_meeting_request": False, "proposed_times": []}
