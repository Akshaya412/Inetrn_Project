import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Boolean, DateTime, JSON, Text, Float, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base, UUIDType


class EmailCategory(str, enum.Enum):
    CRITICAL = "critical"
    HIGH_PRIORITY = "high_priority"
    MEDIUM_PRIORITY = "medium_priority"
    LOW_PRIORITY = "low_priority"
    PROMOTIONS = "promotions"
    SPAM = "spam"
    UNCLASSIFIED = "unclassified"


class Email(Base):
    __tablename__ = "emails"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    gmail_id = Column(String(255), unique=True, index=True)
    thread_id = Column(String(255), index=True)
    subject = Column(Text)
    sender = Column(String(500))
    sender_email = Column(String(255), index=True)
    recipients = Column(JSON, default=[])
    body_text = Column(Text)
    body_html = Column(Text)
    snippet = Column(Text)
    labels = Column(JSON, default=[])
    category = Column(Enum(EmailCategory), default=EmailCategory.UNCLASSIFIED)
    priority_score = Column(Float, default=0.0, index=True)  # 0-100
    sentiment = Column(String(50))  # positive, negative, neutral, urgent
    is_read = Column(Boolean, default=False)
    is_starred = Column(Boolean, default=False)
    has_attachments = Column(Boolean, default=False)
    attachment_names = Column(JSON, default=[])
    received_at = Column(DateTime, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="emails")
    summary = relationship("EmailSummary", back_populates="email", uselist=False, cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="source_email")


class EmailSummary(Base):
    __tablename__ = "email_summaries"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    email_id = Column(UUIDType(), ForeignKey("emails.id"), nullable=False, unique=True)
    one_line = Column(Text)
    detailed = Column(Text)
    action_items = Column(JSON, default=[])  # List of action item strings
    reply_formal = Column(Text)
    reply_casual = Column(Text)
    reply_executive = Column(Text)
    extracted_deadlines = Column(JSON, default=[])
    meeting_request_detected = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    email = relationship("Email", back_populates="summary")
