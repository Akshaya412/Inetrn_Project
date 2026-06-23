from langgraph.graph import StateGraph, END
from app.agents.base_agent import BaseAgent, AgentState
from app.services import calendar_service, ai_service
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import logging
import json

logger = logging.getLogger(__name__)


class CalendarAgent(BaseAgent):
    """
    Calendar Agent — reads events, creates meetings, finds free slots,
    detects scheduling conflicts, and suggests reschedules.
    """

    def __init__(self):
        super().__init__(
            name="CalendarAgent",
            description="Manages Google Calendar: events CRUD, availability, conflict detection",
        )

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)

        graph.add_node("fetch_events", self._fetch_events)
        graph.add_node("detect_conflicts", self._detect_conflicts)
        graph.add_node("route_action", self._route_action)
        graph.add_node("create_event", self._create_event)
        graph.add_node("find_free_slots", self._find_free_slots)
        graph.add_node("finalize", self._finalize)

        graph.set_entry_point("fetch_events")
        graph.add_edge("fetch_events", "detect_conflicts")
        graph.add_edge("detect_conflicts", "route_action")
        graph.add_conditional_edges(
            "route_action",
            self._decide_next_step,
            {
                "create_event": "create_event",
                "find_slots": "find_free_slots",
                "finalize": "finalize",
            },
        )
        graph.add_edge("create_event", "finalize")
        graph.add_edge("find_free_slots", "finalize")
        graph.add_edge("finalize", END)

        return graph

    async def _fetch_events(self, state: AgentState) -> AgentState:
        """Fetch upcoming calendar events."""
        try:
            google_tokens = state["input"].get("google_tokens")
            days_ahead = state["input"].get("days_ahead", 7)

            events = await calendar_service.fetch_events(
                google_tokens,
                time_min=datetime.utcnow(),
                time_max=datetime.utcnow() + timedelta(days=days_ahead),
                max_results=100,
            )
            return {**state, "output": {**state["output"], "events": events}}
        except Exception as e:
            return {**state, "errors": state["errors"] + [f"Fetch events error: {e}"]}

    async def _detect_conflicts(self, state: AgentState) -> AgentState:
        """Detect scheduling conflicts in the calendar."""
        events = state["output"].get("events", [])
        conflicts = []

        # Sort events by start time
        sorted_events = sorted(events, key=lambda e: str(e.get("start_time", "")))

        for i in range(len(sorted_events) - 1):
            e1 = sorted_events[i]
            e2 = sorted_events[i + 1]
            try:
                end1 = datetime.fromisoformat(str(e1["end_time"]).replace("Z", ""))
                start2 = datetime.fromisoformat(str(e2["start_time"]).replace("Z", ""))
                if end1 > start2:
                    conflicts.append({
                        "event1": e1["title"],
                        "event2": e2["title"],
                        "overlap_minutes": int((end1 - start2).total_seconds() / 60),
                    })
            except Exception:
                pass

        # Detect overloaded days (>6 hours of meetings)
        day_loads = {}
        for event in events:
            try:
                start = datetime.fromisoformat(str(event["start_time"]).replace("Z", ""))
                end = datetime.fromisoformat(str(event["end_time"]).replace("Z", ""))
                day = start.date().isoformat()
                duration = (end - start).total_seconds() / 3600
                day_loads[day] = day_loads.get(day, 0) + duration
            except Exception:
                pass

        overloaded_days = [day for day, hours in day_loads.items() if hours > 6]

        return {
            **state,
            "output": {
                **state["output"],
                "conflicts": conflicts,
                "overloaded_days": overloaded_days,
                "day_load_hours": day_loads,
            },
        }

    async def _route_action(self, state: AgentState) -> AgentState:
        """Determine what action to take based on input."""
        action = state["input"].get("action", "view")
        return {**state, "output": {**state["output"], "requested_action": action}}

    def _decide_next_step(self, state: AgentState) -> str:
        action = state["output"].get("requested_action", "view")
        if action == "create":
            return "create_event"
        elif action == "find_slots":
            return "find_slots"
        return "finalize"

    async def _create_event(self, state: AgentState) -> AgentState:
        """Create a calendar event (requires user approval for external invites)."""
        try:
            google_tokens = state["input"].get("google_tokens")
            event_data = state["input"].get("event_data", {})
            attendees = event_data.get("attendees", [])

            # Events with external attendees require approval
            requires_approval = len(attendees) > 0

            action_record = self._create_action_record(
                action="create_calendar_event",
                input_data=event_data,
                requires_approval=requires_approval,
            )

            if not requires_approval:
                start = datetime.fromisoformat(event_data["start_time"])
                end = datetime.fromisoformat(event_data["end_time"])
                created = await calendar_service.create_event(
                    google_tokens_json=google_tokens,
                    title=event_data.get("title", "New Meeting"),
                    start_time=start,
                    end_time=end,
                    description=event_data.get("description", ""),
                    attendees=attendees,
                )
                return {
                    **state,
                    "output": {**state["output"], "created_event": created, "action": action_record},
                    "requires_approval": False,
                }
            else:
                return {
                    **state,
                    "output": {**state["output"], "pending_action": action_record},
                    "requires_approval": True,
                }
        except Exception as e:
            return {**state, "errors": state["errors"] + [f"Create event error: {e}"]}

    async def _find_free_slots(self, state: AgentState) -> AgentState:
        """Find available time slots."""
        try:
            google_tokens = state["input"].get("google_tokens")
            duration = state["input"].get("duration_minutes", 60)
            days = state["input"].get("days_ahead", 5)

            slots = await calendar_service.find_free_slots(
                google_tokens_json=google_tokens,
                duration_minutes=duration,
                days_ahead=days,
            )
            return {**state, "output": {**state["output"], "free_slots": slots}}
        except Exception as e:
            return {**state, "errors": state["errors"] + [f"Find slots error: {e}"]}

    async def _finalize(self, state: AgentState) -> AgentState:
        events = state["output"].get("events", [])
        conflicts = state["output"].get("conflicts", [])
        overloaded = state["output"].get("overloaded_days", [])

        summary = {
            "total_events": len(events),
            "conflicts_detected": len(conflicts),
            "overloaded_days": overloaded,
        }
        return {**state, "output": {**state["output"], "summary": summary}, "completed": True}


calendar_agent = CalendarAgent()
