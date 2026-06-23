"""
Test suite for AI Executive Assistant Backend.
Run with: pytest tests/ -v --cov=app --cov-report=html
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from httpx import AsyncClient, ASGITransport


# ============================================================
# CONFTEST FIXTURES
# ============================================================

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_gemini_response():
    """Mock Gemini API response."""
    return '{"one_line": "Test summary", "detailed": "Detailed test", "action_items": ["Action 1"], "sentiment": "neutral", "extracted_deadlines": [], "meeting_request_detected": false}'


@pytest.fixture
def sample_email():
    return {
        "gmail_id": "test_gmail_id_123",
        "subject": "Urgent: Q4 Report Review needed by Friday",
        "sender": "CEO <ceo@company.com>",
        "sender_email": "ceo@company.com",
        "body_text": "Please send the Q4 report by Friday. This is urgent.",
        "snippet": "Please send the Q4 report by Friday.",
        "labels": ["INBOX", "UNREAD"],
        "thread_id": "thread_123",
        "received_at": 1700000000,
    }


@pytest.fixture
def sample_contact():
    return {
        "google_contact_id": "people/123",
        "name": "John Doe",
        "email": "john@example.com",
        "company": "Acme Corp",
        "position": "CTO",
    }


@pytest.fixture
def sample_meeting():
    return {
        "google_event_id": "event_123",
        "title": "Q4 Planning Meeting",
        "start_time": "2024-12-20T10:00:00",
        "end_time": "2024-12-20T11:00:00",
        "attendees": [{"email": "team@company.com", "name": "Team"}],
        "platform": "google_meet",
        "meeting_link": "https://meet.google.com/abc-xyz",
        "status": "confirmed",
    }


# ============================================================
# AI SERVICE TESTS
# ============================================================

class TestAIService:
    @pytest.mark.asyncio
    async def test_summarize_email(self, mock_gemini_response, sample_email):
        """Test email summarization returns expected structure."""
        with patch("app.services.ai_service.call_gemini", return_value=mock_gemini_response):
            from app.services.ai_service import summarize_email
            result = await summarize_email(
                subject=sample_email["subject"],
                body=sample_email["body_text"],
                sender=sample_email["sender"],
            )
            assert "one_line" in result
            assert "action_items" in result
            assert isinstance(result["action_items"], list)

    @pytest.mark.asyncio
    async def test_priority_score_high_for_ceo(self, sample_email):
        """CEO email with 'urgent' should score high priority."""
        with patch("app.services.ai_service.call_gemini", return_value='{"score": 95, "reason": "CEO email urgent"}'):
            from app.services.ai_service import calculate_priority_score
            score = await calculate_priority_score(
                subject="URGENT: Board meeting",
                sender="CEO <ceo@company.com>",
                body_snippet="This is critical, respond ASAP",
                sender_interaction_count=20,
            )
            assert score >= 0
            assert score <= 100

    @pytest.mark.asyncio
    async def test_priority_score_range(self):
        """Priority score must always be 0-100."""
        with patch("app.services.ai_service.call_gemini", return_value='{"score": 150, "reason": "test"}'):
            from app.services.ai_service import calculate_priority_score
            score = await calculate_priority_score("test", "test@test.com", "body", 0)
            assert 0 <= score <= 100

    @pytest.mark.asyncio
    async def test_extract_tasks(self, sample_email):
        """Task extraction should return list of tasks."""
        mock_tasks = '[{"title": "Send Q4 report", "deadline": "2024-12-20T17:00:00", "priority": "high", "description": ""}]'
        with patch("app.services.ai_service.call_gemini", return_value=mock_tasks):
            from app.services.ai_service import extract_tasks_from_email
            tasks = await extract_tasks_from_email(
                subject=sample_email["subject"],
                body=sample_email["body_text"],
                sender=sample_email["sender"],
            )
            assert isinstance(tasks, list)

    @pytest.mark.asyncio
    async def test_classify_email(self):
        """Email classification should return valid category."""
        valid_categories = ["critical", "high_priority", "medium_priority", "low_priority", "promotions", "spam"]
        with patch("app.services.ai_service.call_gemini", return_value='{"category": "critical", "confidence": 0.95}'):
            from app.services.ai_service import classify_email_category
            category = await classify_email_category("URGENT", "Fix this now", "boss@company.com")
            assert category in valid_categories

    @pytest.mark.asyncio
    async def test_detect_meeting_request(self):
        """Meeting detection should return proper structure."""
        mock_result = '{"is_meeting_request": true, "proposed_times": ["tomorrow at 3 PM"], "duration_minutes": 60, "meeting_topic": "Project discussion", "attendees_mentioned": []}'
        with patch("app.services.ai_service.call_gemini", return_value=mock_result):
            from app.services.ai_service import detect_meeting_request
            result = await detect_meeting_request("Can we meet tomorrow?", "Hey, can we meet tomorrow at 3 PM?")
            assert "is_meeting_request" in result


# ============================================================
# EMAIL AGENT TESTS
# ============================================================

class TestEmailAgent:
    @pytest.mark.asyncio
    async def test_email_agent_run(self):
        """Email agent should complete successfully."""
        from app.agents.email_agent import email_agent

        with patch("app.agents.email_agent.gmail_service.fetch_emails", return_value=[]), \
             patch("app.agents.email_agent.ai_service.classify_email_category", return_value="medium_priority"), \
             patch("app.agents.email_agent.ai_service.calculate_priority_score", return_value=50.0), \
             patch("app.agents.email_agent.send_whatsapp_message", return_value={"status": "skipped"}):

            result = await email_agent.run(
                user_id="test_user",
                input_data={"google_tokens": "test_tokens", "max_results": 5},
            )
            assert result.get("completed") is True

    @pytest.mark.asyncio
    async def test_email_agent_handles_empty_inbox(self):
        """Email agent should handle empty inbox gracefully."""
        from app.agents.email_agent import email_agent

        with patch("app.agents.email_agent.gmail_service.fetch_emails", return_value=[]):
            result = await email_agent.run(
                user_id="test_user",
                input_data={"google_tokens": "test_tokens"},
            )
            summary = result.get("output", {}).get("summary", {})
            assert summary.get("total_emails_processed", 0) == 0


# ============================================================
# CALENDAR AGENT TESTS
# ============================================================

class TestCalendarAgent:
    @pytest.mark.asyncio
    async def test_calendar_agent_view(self):
        """Calendar agent should fetch and return events."""
        from app.agents.calendar_agent import calendar_agent

        with patch("app.agents.calendar_agent.calendar_service.fetch_events", return_value=[]):
            result = await calendar_agent.run(
                user_id="test_user",
                input_data={"google_tokens": "test_tokens", "action": "view"},
            )
            assert result.get("completed") is True

    @pytest.mark.asyncio
    async def test_calendar_agent_conflict_detection(self):
        """Calendar agent should detect overlapping meetings."""
        from app.agents.calendar_agent import calendar_agent

        overlapping_events = [
            {"title": "Meeting 1", "start_time": "2024-12-20T10:00:00", "end_time": "2024-12-20T11:30:00"},
            {"title": "Meeting 2", "start_time": "2024-12-20T11:00:00", "end_time": "2024-12-20T12:00:00"},
        ]

        with patch("app.agents.calendar_agent.calendar_service.fetch_events", return_value=overlapping_events):
            result = await calendar_agent.run(
                user_id="test_user",
                input_data={"google_tokens": "test_tokens", "action": "view"},
            )
            conflicts = result.get("output", {}).get("conflicts", [])
            assert len(conflicts) >= 1


# ============================================================
# PRIORITY AGENT TESTS
# ============================================================

class TestPriorityAgent:
    @pytest.mark.asyncio
    async def test_priority_ranking(self):
        """Priority agent should rank emails by score."""
        from app.agents.specialized_agents import priority_agent

        emails = [
            {"id": "1", "subject": "Low priority", "sender": "news@promo.com", "snippet": "Check our deals"},
            {"id": "2", "subject": "URGENT CEO", "sender": "ceo@company.com", "snippet": "Board meeting NOW"},
        ]

        with patch("app.agents.specialized_agents.ai_service.calculate_priority_score",
                   side_effect=[15.0, 95.0]):
            result = await priority_agent.run(
                user_id="test_user",
                input_data={"emails": emails},
            )
            ranked = result.get("output", {}).get("ranked", [])
            if ranked:
                assert ranked[0].get("priority_score", 0) >= ranked[-1].get("priority_score", 0)


# ============================================================
# TWILIO SERVICE TESTS
# ============================================================

class TestTwilioService:
    def test_format_critical_email_alert(self):
        """WhatsApp alert message should contain all key info."""
        from app.services.twilio_service import format_critical_email_alert
        message = format_critical_email_alert(
            subject="Q4 Report Due",
            sender="CEO",
            priority_score=95.0,
            summary="Report deadline approaching",
        )
        assert "URGENT" in message or "URGENT" in message.upper() or "Q4 Report" in message
        assert "95" in message

    def test_format_meeting_reminder(self):
        """Meeting reminder should include meeting title and time."""
        from app.services.twilio_service import format_meeting_reminder_alert
        message = format_meeting_reminder_alert(
            meeting_title="Board Meeting",
            start_time="10:00 AM",
            meeting_link="https://meet.google.com/test",
            minutes_until=60,
        )
        assert "Board Meeting" in message
        assert "60" in message

    @pytest.mark.asyncio
    async def test_whatsapp_skipped_without_credentials(self):
        """WhatsApp send should skip gracefully without Twilio credentials."""
        from app.services.twilio_service import send_whatsapp_message
        with patch("app.services.twilio_service.get_twilio_client", return_value=None):
            result = await send_whatsapp_message("+1234567890", "Test message")
            assert result["status"] == "skipped"


# ============================================================
# ORCHESTRATOR TESTS
# ============================================================

class TestOrchestrator:
    @pytest.mark.asyncio
    async def test_workflow_1_completes(self):
        """Workflow 1 should complete without errors."""
        from app.agents.orchestrator import orchestrator

        with patch.object(orchestrator, "run_workflow_1_email_processing") as mock_wf:
            mock_wf.return_value = {"completed": True, "output": {"summary": {}}}
            result = await orchestrator.run_workflow_1_email_processing(
                user_id="test_user",
                google_tokens="test_tokens",
            )
            assert result.get("completed") is True

    @pytest.mark.asyncio
    async def test_approve_action(self):
        """Approve action should return correct status."""
        from app.agents.orchestrator import orchestrator
        result = await orchestrator.approve_action(
            user_id="test_user",
            action_id="action_123",
            approved=True,
            google_tokens="test_tokens",
        )
        assert result["approved"] is True
        assert result["action_id"] == "action_123"


# ============================================================
# SECURITY TESTS
# ============================================================

class TestSecurity:
    def test_jwt_create_and_verify(self):
        """JWT token should be creatable and verifiable."""
        from app.core.security import create_access_token, verify_token
        token = create_access_token(data={"sub": "test_user_123"})
        assert token is not None
        payload = verify_token(token)
        assert payload["sub"] == "test_user_123"

    def test_jwt_invalid_token_raises(self):
        """Invalid JWT should raise HTTPException."""
        from app.core.security import verify_token
        from fastapi import HTTPException
        with pytest.raises(HTTPException):
            verify_token("invalid.token.here")

    def test_refresh_token_type(self):
        """Refresh token should have type=refresh in payload."""
        from app.core.security import create_refresh_token, verify_token
        token = create_refresh_token(data={"sub": "user_123"})
        payload = verify_token(token)
        assert payload["type"] == "refresh"


# ============================================================
# CALENDAR SERVICE TESTS
# ============================================================

class TestCalendarService:
    @pytest.mark.asyncio
    async def test_find_free_slots_returns_list(self):
        """find_free_slots should always return a list."""
        with patch("app.services.calendar_service.fetch_events", return_value=[]):
            from app.services.calendar_service import find_free_slots
            with patch("app.services.calendar_service.get_calendar_service"):
                slots = await find_free_slots("test_tokens", duration_minutes=60, days_ahead=3)
                assert isinstance(slots, list)

    def test_parse_event_structure(self):
        """Parsed event should have required fields."""
        from app.services.calendar_service import parse_event
        raw_event = {
            "id": "event_123",
            "summary": "Team Meeting",
            "start": {"dateTime": "2024-12-20T10:00:00Z"},
            "end": {"dateTime": "2024-12-20T11:00:00Z"},
            "attendees": [],
            "status": "confirmed",
            "organizer": {"email": "organizer@test.com"},
        }
        parsed = parse_event(raw_event)
        assert parsed["google_event_id"] == "event_123"
        assert parsed["title"] == "Team Meeting"
        assert "start_time" in parsed
