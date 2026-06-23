from langgraph.graph import StateGraph, END
from app.agents.base_agent import BaseAgent, AgentState
from app.services import ai_service, gmail_service
from app.services.meta_whatsapp_service import (
    send_whatsapp_message,
    format_critical_email_alert,
)
from app.core.config import settings
from typing import Dict, Any, List
import logging
import re

logger = logging.getLogger(__name__)


class EmailAgent(BaseAgent):
    """
    Email Agent — reads, classifies, summarizes, extracts tasks,
    detects urgency, and triggers WhatsApp alerts for critical emails.
    """

    def __init__(self):
        super().__init__(
            name="EmailAgent",
            description="Reads and processes emails: classification, summarization, task extraction",
        )

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)

        graph.add_node("fetch_emails", self._fetch_emails)
        graph.add_node("classify_and_score", self._classify_and_score)
        graph.add_node("summarize", self._summarize)
        graph.add_node("extract_tasks", self._extract_tasks)
        graph.add_node("detect_meeting_requests", self._detect_meeting_requests)
        graph.add_node("trigger_alerts", self._trigger_alerts)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("fetch_emails")
        graph.add_edge("fetch_emails", "classify_and_score")
        graph.add_edge("classify_and_score", "summarize")
        graph.add_edge("summarize", "extract_tasks")
        graph.add_edge("extract_tasks", "detect_meeting_requests")
        graph.add_edge("detect_meeting_requests", "trigger_alerts")
        graph.add_edge("trigger_alerts", "finalize")
        graph.add_edge("finalize", END)

        return graph

    async def _fetch_emails(self, state: AgentState) -> AgentState:
        """Fetch recent unread emails from Gmail (or use prefetched emails if provided)."""
        # If caller already fetched emails (e.g. background enrichment), skip Gmail API call
        prefetched = state["input"].get("prefetched_emails")
        if prefetched:
            logger.info(f"EmailAgent: Using {len(prefetched)} prefetched emails for user {state['user_id']} (skipping Gmail fetch)")
            return {
                **state,
                "output": {**state["output"], "raw_emails": prefetched},
            }

        try:
            google_tokens = state["input"].get("google_tokens")
            query = state["input"].get("query", "is:unread")
            max_results = state["input"].get("max_results", 20)

            emails = await gmail_service.fetch_emails(
                google_tokens,
                max_results=max_results,
                query=query,
            )
            logger.info(f"EmailAgent: Fetched {len(emails)} emails from Gmail for user {state['user_id']}")
            return {
                **state,
                "output": {**state["output"], "raw_emails": emails},
            }
        except Exception as e:
            logger.error(f"EmailAgent fetch error: {e}", exc_info=True)
            return {**state, "errors": state["errors"] + [f"Fetch error: {e}"]}

    async def _classify_and_score(self, state: AgentState) -> AgentState:
        """Classify each email and compute priority score 0-100."""
        from app.services.ai_service import score_to_category
        emails = state["output"].get("raw_emails", [])
        processed = []

        for email in emails:
            try:
                # Use full body text for richer AI analysis; fall back to snippet if empty
                content_for_ai = (
                    email.get("body_text") or email.get("snippet", "")
                ).strip()[:1500]

                priority = await ai_service.calculate_priority_score(
                    subject=email.get("subject", ""),
                    sender=email.get("sender", ""),
                    body_snippet=content_for_ai,
                    sender_interaction_count=email.get("interaction_count", 0),
                )
                # Category ALWAYS derived from score — never an independent AI call
                # This guarantees category tabs always show the correct emails
                category = score_to_category(priority)

                logger.info(
                    f"Email '{email.get('subject', '')[:40]}' scored: "
                    f"priority={priority:.0f} → category={category}"
                )
                processed.append({
                    **email,
                    "category": category,
                    "priority_score": priority,
                })
            except Exception as e:
                logger.error(f"Classification error for email {email.get('gmail_id')}: {e}")
                processed.append({**email, "category": "medium_priority", "priority_score": 50.0})

        return {**state, "output": {**state["output"], "classified_emails": processed}}

    async def _summarize(self, state: AgentState) -> AgentState:
        """Generate AI summaries for high-priority emails."""
        emails = state["output"].get("classified_emails", [])
        summarized = []

        for email in emails:
            # Only summarize high-priority or above
            if email.get("priority_score", 0) >= 40:
                try:
                    summary = await ai_service.summarize_email(
                        subject=email.get("subject", ""),
                        body=email.get("body_text", email.get("snippet", "")),
                        sender=email.get("sender", ""),
                    )
                    replies = await ai_service.generate_reply_suggestions(
                        subject=email.get("subject", ""),
                        body=email.get("body_text", email.get("snippet", "")),
                        sender=email.get("sender", ""),
                    )
                    summarized.append({
                        **email,
                        "summary": summary,
                        "reply_suggestions": replies,
                    })
                except Exception as e:
                    logger.error(f"Summarization error: {e}")
                    summarized.append(email)
            else:
                summarized.append(email)

        return {**state, "output": {**state["output"], "summarized_emails": summarized}}

    async def _extract_tasks(self, state: AgentState) -> AgentState:
        """Extract actionable tasks from emails."""
        emails = state["output"].get("summarized_emails", [])
        all_tasks = []

        for email in emails:
            if email.get("priority_score", 0) >= 50:
                try:
                    tasks = await ai_service.extract_tasks_from_email(
                        subject=email.get("subject", ""),
                        body=email.get("body_text", email.get("snippet", "")),
                        sender=email.get("sender", ""),
                    )
                    for task in tasks:
                        task["source_email_gmail_id"] = email.get("gmail_id")
                        all_tasks.append(task)
                except Exception as e:
                    logger.error(f"Task extraction error: {e}")

        return {**state, "output": {**state["output"], "extracted_tasks": all_tasks}}

    async def _detect_meeting_requests(self, state: AgentState) -> AgentState:
        """Detect meeting requests in emails."""
        emails = state["output"].get("summarized_emails", [])
        meeting_requests = []

        for email in emails:
            try:
                result = await ai_service.detect_meeting_request(
                    subject=email.get("subject", ""),
                    body=email.get("body_text", email.get("snippet", "")),
                )
                if result.get("is_meeting_request"):
                    meeting_requests.append({
                        **result,
                        "source_email_gmail_id": email.get("gmail_id"),
                        "sender": email.get("sender", ""),
                        "subject": email.get("subject", ""),
                    })
            except Exception as e:
                logger.error(f"Meeting detection error: {e}")

        return {
            **state,
            "output": {**state["output"], "meeting_requests": meeting_requests},
        }

    async def _trigger_alerts(self, state: AgentState) -> AgentState:
        """Send WhatsApp alerts for critical emails (priority > threshold)."""
        emails = state["output"].get("summarized_emails", [])
        alerts_sent = []
        user_whatsapp = state["input"].get("whatsapp_number")

        if not user_whatsapp:
            return state

        for email in emails:
            score = email.get("priority_score", 0)
            if score >= settings.WHATSAPP_PRIORITY_THRESHOLD:
                try:
                    summary = email.get("summary", {}).get("one_line", email.get("snippet", ""))
                    message = format_critical_email_alert(
                        subject=email.get("subject", ""),
                        sender=email.get("sender", ""),
                        priority_score=score,
                        summary=summary,
                    )
                    result = await send_whatsapp_message(
                        to_number=user_whatsapp,
                        message=message,
                        trigger_reason=f"priority_score={score:.0f}",
                    )
                    alerts_sent.append({"email_id": email.get("gmail_id"), "result": result})
                except Exception as e:
                    logger.error(f"WhatsApp alert error: {e}")

        return {**state, "output": {**state["output"], "alerts_sent": alerts_sent}}

    async def _finalize(self, state: AgentState) -> AgentState:
        """Finalize and summarize agent results."""
        emails = state["output"].get("summarized_emails", [])
        tasks = state["output"].get("extracted_tasks", [])
        meeting_requests = state["output"].get("meeting_requests", [])
        alerts = state["output"].get("alerts_sent", [])

        summary = {
            "total_emails_processed": len(emails),
            "critical_emails": len([e for e in emails if e.get("priority_score", 0) >= 90]),
            "high_priority_emails": len([e for e in emails if e.get("priority_score", 0) >= 70]),
            "tasks_extracted": len(tasks),
            "meeting_requests_detected": len(meeting_requests),
            "whatsapp_alerts_sent": len(alerts),
        }

        return {
            **state,
            "output": {**state["output"], "summary": summary},
            "completed": True,
        }


# Singleton instance
email_agent = EmailAgent()
