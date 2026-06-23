"""
Multi-Agent Orchestrator — coordinates the 3 main automation workflows
and manages the agent approval queue.
"""
from app.agents.email_agent import email_agent
from app.agents.calendar_agent import calendar_agent
from app.agents.specialized_agents import (
    meeting_scheduler_agent,
    priority_agent,
    whatsapp_agent,
    task_agent,
    briefing_agent,
    weekly_agent,
    reminder_agent,
    contact_agent,
)
from app.core.websocket import ws_manager
from app.services.email_persistence import persist_processed_emails
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class AgentOrchestrator:
    """
    Coordinates multi-agent workflows:
    
    Workflow 1: Email → Classify → Prioritize → Extract Tasks → Dashboard → WhatsApp
    Workflow 2: Email → Detect Meeting Request → Check Calendar → Create Event
    Workflow 3: Deadline Detected → Create Task → Reminder → Notification
    """

    async def run_workflow_1_email_processing(
        self,
        user_id: str,
        google_tokens: str,
        whatsapp_number: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Workflow 1: Comprehensive email processing pipeline.
        Email arrives → AI summarizes → Priority assigned → Tasks extracted
        → Dashboard updated → WhatsApp sent if urgent.
        """
        logger.info(f"Orchestrator: Starting Workflow 1 for user {user_id}")

        # Step 1: Email Agent (fetch + classify + summarize + extract tasks + alert)
        email_result = await email_agent.run(
            user_id=user_id,
            input_data={
                "google_tokens": google_tokens,
                "whatsapp_number": whatsapp_number,
                "max_results": 20,
                "query": "is:unread newer_than:1d",
            },
        )

        summarized = email_result.get("output", {}).get("summarized_emails", [])
        await persist_processed_emails(user_id, summarized)

        # Notify frontend via WebSocket
        await ws_manager.send_to_user(user_id, {
            "event": "workflow_1_complete",
            "data": {
                "summary": email_result.get("output", {}).get("summary", {}),
                "has_critical_emails": bool(
                    email_result.get("output", {}).get("summary", {}).get("critical_emails", 0)
                ),
            },
        })

        return email_result

    async def run_workflow_2_meeting_scheduler(
        self,
        user_id: str,
        google_tokens: str,
        email_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Workflow 2: Detect meeting request in email → Check calendar
        → Find slot → Create event → Send invitation.
        """
        logger.info(f"Orchestrator: Starting Workflow 2 (meeting scheduler) for user {user_id}")

        result = await meeting_scheduler_agent.run(
            user_id=user_id,
            input_data={
                "google_tokens": google_tokens,
                "email": email_data,
            },
        )

        if result.get("requires_approval"):
            pending = result.get("output", {}).get("pending_action", {})
            await ws_manager.send_to_user(user_id, {
                "event": "approval_required",
                "data": {
                    "id": pending.get("id", f"action-{user_id}"),
                    "agent_name": "MeetingSchedulerAgent",
                    "action": pending.get("action", "schedule_meeting"),
                    "input_data": pending,
                    "created_at": pending.get("created_at"),
                },
            })

        return result

    async def run_workflow_3_deadline_handling(
        self,
        user_id: str,
        tasks: list,
        meetings: list,
    ) -> Dict[str, Any]:
        """
        Workflow 3: Deadline detected → Create task → Add reminder → Send notifications.
        """
        logger.info(f"Orchestrator: Starting Workflow 3 (deadline handler) for user {user_id}")

        result = await reminder_agent.run(
            user_id=user_id,
            input_data={"tasks": tasks, "meetings": meetings},
        )

        reminders = result.get("output", {}).get("reminders", [])
        for reminder in reminders:
            await ws_manager.send_to_user(user_id, {
                "event": "reminder",
                "data": reminder,
            })

        return result

    async def run_daily_briefing(
        self,
        user_id: str,
        user_name: str,
        important_emails: list,
        todays_meetings: list,
        pending_tasks: list,
    ) -> Dict[str, Any]:
        """Generate and push daily morning briefing."""
        result = await briefing_agent.run(
            user_id=user_id,
            input_data={
                "user_name": user_name,
                "important_emails": important_emails,
                "todays_meetings": todays_meetings,
                "pending_tasks": pending_tasks,
            },
        )

        briefing = result.get("output", {}).get("briefing", "")
        await ws_manager.send_to_user(user_id, {
            "event": "daily_briefing",
            "data": {"content": briefing},
        })
        return result

    async def run_weekly_report(
        self,
        user_id: str,
        user_name: str,
        metrics: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generate weekly intelligence report."""
        result = await weekly_agent.run(
            user_id=user_id,
            input_data={"user_name": user_name, "metrics": metrics},
        )
        report = result.get("output", {}).get("report", "")
        await ws_manager.send_to_user(user_id, {
            "event": "weekly_report",
            "data": {"content": report},
        })
        return result

    async def approve_action(
        self,
        user_id: str,
        action_id: str,
        approved: bool,
        google_tokens: str,
    ) -> Dict[str, Any]:
        """
        Execute an approved agent action or discard a rejected one.
        High-risk actions (send email, schedule meeting) always go through here.
        """
        # In production: look up action from DB, execute if approved
        logger.info(
            f"Orchestrator: Action {action_id} {'approved' if approved else 'rejected'} by user {user_id}"
        )
        return {"action_id": action_id, "approved": approved, "executed": approved}


orchestrator = AgentOrchestrator()
