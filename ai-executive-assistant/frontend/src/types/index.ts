// ============================================================
// Core Types
// ============================================================

export interface User {
  id: string;
  email: string;
  name: string;
  picture?: string;
  whatsapp_number?: string;
  timezone: string;
  is_admin: boolean;
}

export interface Email {
  id: string;
  gmail_id: string;
  subject: string;
  sender: string;
  sender_email?: string;
  snippet?: string;
  body_text?: string;
  category: EmailCategory;
  priority_score: number;
  sentiment?: string;
  is_read: boolean;
  is_starred?: boolean;
  received_at: string;
  summary?: EmailSummary;
}

export type EmailCategory =
  | 'critical'
  | 'high_priority'
  | 'medium_priority'
  | 'low_priority'
  | 'promotions'
  | 'spam'
  | 'unclassified';

export interface EmailSummary {
  one_line: string;
  detailed: string;
  action_items: string[];
  reply_formal?: string;
  reply_casual?: string;
  reply_executive?: string;
  extracted_deadlines?: string[];
  meeting_request_detected?: boolean;
}

export interface Meeting {
  id: string;
  title: string;
  description?: string;
  start_time: string;
  end_time: string;
  meeting_link?: string;
  platform: 'google_meet' | 'zoom' | 'teams' | 'in_person' | 'other';
  attendees: Attendee[];
  status: 'confirmed' | 'tentative' | 'cancelled';
  agenda?: string;
  preparation_notes?: string;
}

export interface Attendee {
  email: string;
  name: string;
  response_status: 'accepted' | 'declined' | 'needsAction' | 'tentative';
}

export interface Task {
  id: string;
  title: string;
  description?: string;
  priority: 'critical' | 'high' | 'medium' | 'low';
  status: 'todo' | 'in_progress' | 'done' | 'cancelled';
  deadline?: string;
  is_auto_extracted: boolean;
  source_email_id?: string;
}

export interface Contact {
  id: string;
  name: string;
  email: string;
  phone?: string;
  company?: string;
  position?: string;
  relationship_score: number;
  last_interaction?: string;
  is_vip: boolean;
  is_dormant: boolean;
  follow_up_suggested: boolean;
  photo_url?: string;
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  message: string;
  priority: 'normal' | 'high' | 'critical';
  is_read: boolean;
  created_at: string;
}

export interface AgentAction {
  id: string;
  agent_name: string;
  action: string;
  input_data: Record<string, unknown>;
  created_at: string;
}

export interface DashboardStats {
  total_emails: number;
  critical_emails: number;
  todays_meetings: number;
  pending_tasks: number;
  overdue_tasks: number;
  productivity_score: number;
}

export interface FreeSlot {
  start: string;
  end: string;
  display: string;
}

export interface AgentStatus {
  agent_name: string;
  status: 'active' | 'running' | 'idle' | 'error';
  last_run?: string;
}
