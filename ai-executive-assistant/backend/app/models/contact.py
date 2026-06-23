import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Boolean, DateTime, JSON, Text, Float, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base, UUIDType


class Contact(Base):
    __tablename__ = "contacts"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    google_contact_id = Column(String(255), index=True)
    name = Column(String(255), index=True)
    email = Column(String(255), index=True)
    phone = Column(String(50))
    company = Column(String(255))
    position = Column(String(255))
    department = Column(String(255))
    photo_url = Column(String(500))
    relationship_score = Column(Float, default=50.0)  # 0-100
    interaction_count = Column(Integer, default=0)
    last_interaction = Column(DateTime)
    first_interaction = Column(DateTime)
    tags = Column(JSON, default=[])
    notes = Column(Text)
    is_vip = Column(Boolean, default=False)
    is_dormant = Column(Boolean, default=False)  # No interaction in 30+ days
    follow_up_suggested = Column(Boolean, default=False)
    ai_insights = Column(JSON, default={})  # Stored AI analysis
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="contacts")


class Meeting(Base):
    __tablename__ = "meetings"

    id = Column(UUIDType(), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUIDType(), ForeignKey("users.id"), nullable=False, index=True)
    google_event_id = Column(String(255), unique=True, index=True)
    calendar_id = Column(String(255))
    title = Column(String(500))
    description = Column(Text)
    location = Column(String(500))
    meeting_link = Column(String(500))  # Google Meet / Zoom / Teams URL
    platform = Column(String(50))  # google_meet, zoom, teams, in_person
    start_time = Column(DateTime, nullable=False, index=True)
    end_time = Column(DateTime, nullable=False)
    attendees = Column(JSON, default=[])  # List of {name, email, response_status}
    organizer_email = Column(String(255))
    is_organizer = Column(Boolean, default=False)
    status = Column(String(50), default="confirmed")  # confirmed, tentative, cancelled
    recurrence = Column(JSON)
    agenda = Column(Text)  # AI-generated agenda
    preparation_notes = Column(Text)  # AI meeting prep
    minutes = Column(Text)  # AI post-meeting minutes
    action_items_post = Column(JSON, default=[])  # Post-meeting action items
    source_email_id = Column(UUIDType(), ForeignKey("emails.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="meetings")
