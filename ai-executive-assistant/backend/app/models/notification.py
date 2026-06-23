import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Boolean, DateTime, JSON, Text, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base, UUIDType


class NotificationType(str, enum.Enum):
    EMAIL_ALERT = "email_alert"
    MEETING_REMINDER = "meeting_reminder"
    TASK_DUE = "task_due"
    AGENT_ACTION = "agent_action"
    DAILY_BRIEFING = "daily_briefing"
    WEEKLY_REPORT = "weekly_report"
    SYSTEM = "system"


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    type = Column(Enum(NotificationType), nullable=False)
    title = Column(String(255))
    message = Column(Text)
    data = Column(JSON, default={})  # Extra payload (email_id, meeting_id, etc.)
    priority = Column(String(20), default="normal")  # normal, high, critical
    is_read = Column(Boolean, default=False, index=True)
    read_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    user = relationship("User", back_populates="notifications")


class WhatsAppLog(Base):
    __tablename__ = "whatsapp_logs"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    to_number = Column(String(30))
    message = Column(Text)
    status = Column(String(50))  # queued, sent, delivered, failed
    twilio_sid = Column(String(100))
    error_message = Column(Text)
    trigger_reason = Column(String(255))  # e.g. "priority > 90", "no response 4h"
    sent_at = Column(DateTime, default=datetime.utcnow)


class AgentAction(Base):
    __tablename__ = "agent_actions"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    agent_name = Column(String(100), nullable=False, index=True)
    action = Column(String(200), nullable=False)
    input_data = Column(JSON, default={})
    output_data = Column(JSON, default={})
    requires_approval = Column(Boolean, default=False)
    is_approved = Column(Boolean, nullable=True)  # None=pending, True=approved, False=rejected
    approved_by = Column(String(255))  # user email
    approved_at = Column(DateTime)
    executed_at = Column(DateTime)
    status = Column(String(50), default="pending")  # pending, approved, rejected, executed, failed
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    user = relationship("User", back_populates="agent_actions")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=True)
    event_type = Column(String(100), nullable=False, index=True)
    description = Column(Text)
    ip_address = Column(String(50))
    user_agent = Column(Text)
    extra_data = Column(JSON, default={})  # renamed from metadata (reserved by SQLAlchemy)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
