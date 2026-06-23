"""
Meeting Scheduler Agent, Priority Detection Agent, Contact Intelligence Agent,
WhatsApp Alert Agent, Reminder Agent, Task Extraction Agent,
Daily Briefing Agent, Weekly Intelligence Agent.
"""
from langgraph.graph import StateGraph, END
from app.agents.base_agent import BaseAgent, AgentState
from app.services import ai_service, calendar_service
from app.services import meta_whatsapp_service as twilio_service  # using Meta Cloud API
from app.core.config import settings
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import logging
import json

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Meeting Scheduler Agent
# ---------------------------------------------------------------------------
class MeetingSchedulerAgent(BaseAgent):
    """Detects meeting requests in emails and schedules them on Google Calendar."""

    def __init__(self):
        super().__init__("MeetingSchedulerAgent", "Detects meeting requests and auto-schedules")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("detect_request", self._detect_request)
        graph.add_node("check_availability", self._check_availability)
        graph.add_node("propose_schedule", self._propose_schedule)
        graph.add_node("create_event", self._create_event)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("detect_request")
        graph.add_conditional_edges(
            "detect_request",
            lambda s: "check_availability" if s["output"].get("is_meeting_request") else "finalize",
            {"check_availability": "check_availability", "finalize": "finalize"},
        )
        graph.add_edge("check_availability", "propose_schedule")
        graph.add_edge("propose_schedule", "create_event")
        graph.add_edge("create_event", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _detect_request(self, state: AgentState) -> AgentState:
        email = state["input"].get("email", {})
        result = await ai_service.detect_meeting_request(
            subject=email.get("subject", ""),
            body=email.get("body_text", email.get("snippet", "")),
        )
        return {**state, "output": {**state["output"], **result}}

    async def _check_availability(self, state: AgentState) -> AgentState:
        google_tokens = state["input"].get("google_tokens")
        duration = state["output"].get("duration_minutes", 60)
        slots = await calendar_service.find_free_slots(
            google_tokens_json=google_tokens,
            duration_minutes=duration,
            days_ahead=7,
        )
        return {**state, "output": {**state["output"], "available_slots": slots[:5]}}

    async def _propose_schedule(self, state: AgentState) -> AgentState:
        """Use AI to pick the best slot based on proposed times."""
        slots = state["output"].get("available_slots", [])
        proposed_times = state["output"].get("proposed_times", [])

        prompt = f"""A meeting request was received with these proposed times: {proposed_times}
Available calendar slots: {json.dumps(slots, default=str)}

Pick the best slot and return JSON:
{{"selected_slot_start": "ISO datetime", "selected_slot_end": "ISO datetime", "reasoning": "Why this slot"}}"""

        try:
            result = await ai_service.call_gemini(prompt, json_response=True)
            schedule = json.loads(result)
            return {**state, "output": {**state["output"], "proposed_schedule": schedule}}
        except Exception as e:
            if slots:
                return {**state, "output": {**state["output"], "proposed_schedule": slots[0]}}
            return state

    async def _create_event(self, state: AgentState) -> AgentState:
        """Create the meeting event — requires user approval."""
        proposed = state["output"].get("proposed_schedule", {})
        email = state["input"].get("email", {})
        sender_email = email.get("sender_email", "")

        action = self._create_action_record(
            action="schedule_meeting",
            input_data={
                "title": f"Meeting: {email.get('subject', 'New Meeting')}",
                "start_time": proposed.get("selected_slot_start") or proposed.get("start"),
                "end_time": proposed.get("selected_slot_end") or proposed.get("end"),
                "attendees": [sender_email] if sender_email else [],
            },
            requires_approval=True,  # Always require approval for scheduling
        )
        return {
            **state,
            "output": {**state["output"], "pending_action": action},
            "requires_approval": True,
        }

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# Priority Detection Agent
# ---------------------------------------------------------------------------
class PriorityAgent(BaseAgent):
    """Calculates email priority score 0-100 using multi-factor analysis."""

    def __init__(self):
        super().__init__("PriorityAgent", "Multi-factor email priority scoring 0-100")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("score_emails", self._score_emails)
        graph.add_node("rank_and_sort", self._rank_and_sort)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("score_emails")
        graph.add_edge("score_emails", "rank_and_sort")
        graph.add_edge("rank_and_sort", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _score_emails(self, state: AgentState) -> AgentState:
        emails = state["input"].get("emails", [])
        scored = []
        for email in emails:
            score = await ai_service.calculate_priority_score(
                subject=email.get("subject", ""),
                sender=email.get("sender", ""),
                body_snippet=email.get("snippet", ""),
                sender_interaction_count=email.get("interaction_count", 0),
            )
            scored.append({**email, "priority_score": score})
        return {**state, "output": {**state["output"], "scored_emails": scored}}

    async def _rank_and_sort(self, state: AgentState) -> AgentState:
        emails = state["output"].get("scored_emails", [])
        ranked = sorted(emails, key=lambda x: x.get("priority_score", 0), reverse=True)

        categories = {
            "critical": [e for e in ranked if e["priority_score"] >= 90],
            "high": [e for e in ranked if 70 <= e["priority_score"] < 90],
            "medium": [e for e in ranked if 40 <= e["priority_score"] < 70],
            "low": [e for e in ranked if e["priority_score"] < 40],
        }
        return {**state, "output": {**state["output"], "ranked": ranked, "by_category": categories}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# Contact Intelligence Agent
# ---------------------------------------------------------------------------
class ContactAgent(BaseAgent):
    """Analyzes contacts, scores relationships, detects dormant connections."""

    def __init__(self):
        super().__init__("ContactAgent", "Contact relationship analysis and follow-up suggestions")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("analyze_contacts", self._analyze_contacts)
        graph.add_node("score_relationships", self._score_relationships)
        graph.add_node("detect_dormant", self._detect_dormant)
        graph.add_node("suggest_followups", self._suggest_followups)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("analyze_contacts")
        graph.add_edge("analyze_contacts", "score_relationships")
        graph.add_edge("score_relationships", "detect_dormant")
        graph.add_edge("detect_dormant", "suggest_followups")
        graph.add_edge("suggest_followups", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _analyze_contacts(self, state: AgentState) -> AgentState:
        contacts = state["input"].get("contacts", [])
        email_history = state["input"].get("email_history", {})
        enriched = []
        for contact in contacts:
            email = contact.get("email", "")
            count = email_history.get(email, 0)
            enriched.append({**contact, "interaction_count": count})
        return {**state, "output": {**state["output"], "enriched_contacts": enriched}}

    async def _score_relationships(self, state: AgentState) -> AgentState:
        contacts = state["output"].get("enriched_contacts", [])
        scored = []
        for c in contacts:
            count = c.get("interaction_count", 0)
            last = c.get("last_interaction")
            score = min(100, count * 5)
            if last:
                try:
                    delta = (datetime.utcnow() - datetime.fromisoformat(str(last))).days
                    if delta <= 7:
                        score = min(100, score + 20)
                    elif delta > 30:
                        score = max(0, score - 30)
                except Exception:
                    pass
            scored.append({**c, "relationship_score": score})
        return {**state, "output": {**state["output"], "scored_contacts": scored}}

    async def _detect_dormant(self, state: AgentState) -> AgentState:
        contacts = state["output"].get("scored_contacts", [])
        dormant = []
        for c in contacts:
            last = c.get("last_interaction")
            if last:
                try:
                    delta = (datetime.utcnow() - datetime.fromisoformat(str(last))).days
                    if delta > 30:
                        dormant.append({**c, "days_dormant": delta})
                except Exception:
                    pass
        return {**state, "output": {**state["output"], "dormant_contacts": dormant}}

    async def _suggest_followups(self, state: AgentState) -> AgentState:
        dormant = state["output"].get("dormant_contacts", [])
        suggestions = []
        for c in dormant[:10]:
            suggestions.append({
                "contact_name": c.get("name"),
                "email": c.get("email"),
                "company": c.get("company"),
                "days_since_contact": c.get("days_dormant"),
                "suggestion": f"Reconnect with {c.get('name')} from {c.get('company')} — last contact {c.get('days_dormant')} days ago.",
            })
        return {**state, "output": {**state["output"], "followup_suggestions": suggestions}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# WhatsApp Alert Agent
# ---------------------------------------------------------------------------
class WhatsAppAgent(BaseAgent):
    """Sends WhatsApp alerts for critical emails and upcoming deadlines."""

    def __init__(self):
        super().__init__("WhatsAppAgent", "Sends Twilio WhatsApp alerts for urgent items")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("check_triggers", self._check_triggers)
        graph.add_node("send_alerts", self._send_alerts)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("check_triggers")
        graph.add_edge("check_triggers", "send_alerts")
        graph.add_edge("send_alerts", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _check_triggers(self, state: AgentState) -> AgentState:
        alerts = []
        critical_emails = state["input"].get("critical_emails", [])
        upcoming_meetings = state["input"].get("upcoming_meetings", [])
        due_tasks = state["input"].get("due_tasks", [])

        for email in critical_emails:
            if email.get("priority_score", 0) >= settings.WHATSAPP_PRIORITY_THRESHOLD:
                alerts.append({"type": "critical_email", "data": email})

        for meeting in upcoming_meetings:
            alerts.append({"type": "meeting_reminder", "data": meeting})

        for task in due_tasks:
            alerts.append({"type": "deadline", "data": task})

        return {**state, "output": {**state["output"], "triggers": alerts}}

    async def _send_alerts(self, state: AgentState) -> AgentState:
        triggers = state["output"].get("triggers", [])
        to_number = state["input"].get("whatsapp_number", "")
        results = []

        for trigger in triggers:
            if trigger["type"] == "critical_email":
                email = trigger["data"]
                msg = twilio_service.format_critical_email_alert(
                    subject=email.get("subject", ""),
                    sender=email.get("sender", ""),
                    priority_score=email.get("priority_score", 90),
                    summary=email.get("summary", {}).get("one_line", ""),
                )
            elif trigger["type"] == "meeting_reminder":
                meeting = trigger["data"]
                msg = twilio_service.format_meeting_reminder_alert(
                    meeting_title=meeting.get("title", ""),
                    start_time=str(meeting.get("start_time", "")),
                    meeting_link=meeting.get("meeting_link", ""),
                )
            elif trigger["type"] == "deadline":
                task = trigger["data"]
                msg = twilio_service.format_deadline_alert(
                    task_title=task.get("title", ""),
                    deadline=str(task.get("deadline", "")),
                    priority=task.get("priority", "medium"),
                )
            else:
                continue

            result = await twilio_service.send_whatsapp_message(
                to_number=to_number, message=msg, trigger_reason=trigger["type"]
            )
            results.append(result)

        return {**state, "output": {**state["output"], "sent_alerts": results}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# Reminder Agent
# ---------------------------------------------------------------------------
class ReminderAgent(BaseAgent):
    """Generates reminders for tasks, meetings, and deadlines."""

    def __init__(self):
        super().__init__("ReminderAgent", "Time-based reminders at 3d/1d/1h intervals")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("check_upcoming", self._check_upcoming)
        graph.add_node("generate_reminders", self._generate_reminders)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("check_upcoming")
        graph.add_edge("check_upcoming", "generate_reminders")
        graph.add_edge("generate_reminders", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _check_upcoming(self, state: AgentState) -> AgentState:
        now = datetime.utcnow()
        intervals = [
            ("3_days", now + timedelta(days=3)),
            ("1_day", now + timedelta(days=1)),
            ("1_hour", now + timedelta(hours=1)),
        ]

        tasks = state["input"].get("tasks", [])
        meetings = state["input"].get("meetings", [])
        upcoming = []

        for interval_name, target_time in intervals:
            for item in tasks + meetings:
                deadline_str = item.get("deadline") or item.get("start_time")
                if deadline_str:
                    try:
                        deadline = datetime.fromisoformat(str(deadline_str).replace("Z", ""))
                        if abs((deadline - target_time).total_seconds()) < 1800:  # within 30 min window
                            upcoming.append({
                                "item": item,
                                "interval": interval_name,
                                "item_type": "meeting" if "start_time" in item else "task",
                            })
                    except Exception:
                        pass

        return {**state, "output": {**state["output"], "upcoming_items": upcoming}}

    async def _generate_reminders(self, state: AgentState) -> AgentState:
        items = state["output"].get("upcoming_items", [])
        reminders = []
        for item_data in items:
            item = item_data["item"]
            interval = item_data["interval"]
            item_type = item_data["item_type"]

            interval_labels = {"3_days": "3 days", "1_day": "tomorrow", "1_hour": "1 hour"}
            label = interval_labels.get(interval, interval)

            if item_type == "meeting":
                title = f"📅 Meeting in {label}: {item.get('title', '')}"
            else:
                title = f"⏰ Task due in {label}: {item.get('title', '')}"

            reminders.append({
                "title": title,
                "channel": "dashboard",
                "item_id": item.get("id"),
                "item_type": item_type,
                "interval": interval,
            })

        return {**state, "output": {**state["output"], "reminders": reminders}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# Task Extraction Agent
# ---------------------------------------------------------------------------
class TaskAgent(BaseAgent):
    """Extracts tasks from emails and converts them to structured tasks."""

    def __init__(self):
        super().__init__("TaskAgent", "Extracts structured tasks from emails")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("extract", self._extract)
        graph.add_node("enrich", self._enrich)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("extract")
        graph.add_edge("extract", "enrich")
        graph.add_edge("enrich", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _extract(self, state: AgentState) -> AgentState:
        emails = state["input"].get("emails", [])
        all_tasks = []
        for email in emails:
            tasks = await ai_service.extract_tasks_from_email(
                subject=email.get("subject", ""),
                body=email.get("body_text", email.get("snippet", "")),
                sender=email.get("sender", ""),
            )
            for task in tasks:
                task["source_email_id"] = email.get("id")
                task["is_auto_extracted"] = True
            all_tasks.extend(tasks)
        return {**state, "output": {**state["output"], "raw_tasks": all_tasks}}

    async def _enrich(self, state: AgentState) -> AgentState:
        tasks = state["output"].get("raw_tasks", [])
        enriched = []
        for task in tasks:
            priority_map = {"high": "high", "medium": "medium", "low": "low", "critical": "critical"}
            task["priority"] = priority_map.get(task.get("priority", "medium").lower(), "medium")
            enriched.append(task)
        return {**state, "output": {**state["output"], "tasks": enriched}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# Daily Briefing Agent
# ---------------------------------------------------------------------------
class BriefingAgent(BaseAgent):
    """Generates morning daily briefings with emails, meetings, tasks, and AI suggestions."""

    def __init__(self):
        super().__init__("BriefingAgent", "Morning daily briefing generator")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("collect_data", self._collect_data)
        graph.add_node("generate_briefing", self._generate_briefing)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("collect_data")
        graph.add_edge("collect_data", "generate_briefing")
        graph.add_edge("generate_briefing", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _collect_data(self, state: AgentState) -> AgentState:
        emails = state["input"].get("important_emails", [])
        meetings = state["input"].get("todays_meetings", [])
        tasks = state["input"].get("pending_tasks", [])
        return {
            **state,
            "output": {**state["output"], "emails": emails, "meetings": meetings, "tasks": tasks},
        }

    async def _generate_briefing(self, state: AgentState) -> AgentState:
        briefing = await ai_service.generate_daily_briefing(
            emails=state["output"]["emails"],
            meetings=state["output"]["meetings"],
            tasks=state["output"]["tasks"],
            user_name=state["input"].get("user_name", "Executive"),
        )
        return {**state, "output": {**state["output"], "briefing": briefing}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# ---------------------------------------------------------------------------
# Weekly Intelligence Agent
# ---------------------------------------------------------------------------
class WeeklyAgent(BaseAgent):
    """Generates weekly productivity report and intelligence summary."""

    def __init__(self):
        super().__init__("WeeklyAgent", "Weekly intelligence and productivity report generator")

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)
        graph.add_node("collect_metrics", self._collect_metrics)
        graph.add_node("generate_report", self._generate_report)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("collect_metrics")
        graph.add_edge("collect_metrics", "generate_report")
        graph.add_edge("generate_report", "finalize")
        graph.add_edge("finalize", END)
        return graph

    async def _collect_metrics(self, state: AgentState) -> AgentState:
        metrics = state["input"].get("metrics", {})
        return {**state, "output": {**state["output"], "metrics": metrics}}

    async def _generate_report(self, state: AgentState) -> AgentState:
        m = state["output"]["metrics"]
        report = await ai_service.generate_weekly_report(
            meetings_attended=m.get("meetings_attended", 0),
            emails_received=m.get("emails_received", 0),
            emails_sent=m.get("emails_sent", 0),
            tasks_completed=m.get("tasks_completed", 0),
            tasks_pending=m.get("tasks_pending", 0),
            avg_response_time_hours=m.get("avg_response_time_hours", 4.0),
            top_contacts=m.get("top_contacts", []),
            user_name=state["input"].get("user_name", "Executive"),
        )
        return {**state, "output": {**state["output"], "report": report}}

    async def _finalize(self, state: AgentState) -> AgentState:
        return {**state, "completed": True}


# Singleton instances
meeting_scheduler_agent = MeetingSchedulerAgent()
priority_agent = PriorityAgent()
contact_agent = ContactAgent()
whatsapp_agent = WhatsAppAgent()
reminder_agent = ReminderAgent()
task_agent = TaskAgent()
briefing_agent = BriefingAgent()
weekly_agent = WeeklyAgent()
