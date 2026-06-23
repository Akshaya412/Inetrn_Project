import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Boolean, DateTime, JSON, Text, Float, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base, UUIDType


class TaskStatus(str, enum.Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"


class TaskPriority(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Task(Base):
    __tablename__ = "tasks"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    source_email_id = Column(UUIDType(), ForeignKey("emails.id"), nullable=True)
    title = Column(String(500), nullable=False)
    description = Column(Text)
    priority = Column(Enum(TaskPriority), default=TaskPriority.MEDIUM)
    status = Column(Enum(TaskStatus), default=TaskStatus.TODO, index=True)
    deadline = Column(DateTime, index=True)
    completed_at = Column(DateTime)
    tags = Column(JSON, default=[])
    is_auto_extracted = Column(Boolean, default=False)  # Extracted by AI from email
    ai_confidence = Column(Float)  # Confidence score of AI extraction
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="tasks")
    source_email = relationship("Email", back_populates="tasks")
    reminders = relationship("Reminder", back_populates="task", cascade="all, delete-orphan")


class Reminder(Base):
    __tablename__ = "reminders"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    task_id = Column(UUIDType(), ForeignKey("tasks.id"), nullable=True)
    meeting_id = Column(UUIDType(), ForeignKey("meetings.id"), nullable=True)
    title = Column(String(500))
    message = Column(Text)
    remind_at = Column(DateTime, nullable=False, index=True)
    channel = Column(String(50), default="dashboard")  # dashboard, email, whatsapp
    is_sent = Column(Boolean, default=False, index=True)
    sent_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    task = relationship("Task", back_populates="reminders")
