import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Calendar, Clock, Video, Users, ChevronLeft, ChevronRight,
  Zap, Plus, X, Loader2, CheckCircle, AlertCircle, Mail, Phone
} from 'lucide-react';
import { calendarApi } from '../api/client';
import type { Meeting } from '../types';
import { format, startOfWeek, addDays, isSameDay } from 'date-fns';
import clsx from 'clsx';
import toast from 'react-hot-toast';

const PLATFORM_ICONS: Record<string, string> = {
  google_meet: '🎥', zoom: '📹', teams: '💼', in_person: '📍', other: '📞',
};

// ──────────────────────────────────────────────
// New Event Modal
// ──────────────────────────────────────────────
interface CreateEventModalProps {
  onClose: () => void;
  onCreated: () => void;
}

function CreateEventModal({ onClose, onCreated }: CreateEventModalProps) {
  const now = new Date();
  const roundedNow = new Date(now);
  roundedNow.setMinutes(Math.ceil(now.getMinutes() / 30) * 30, 0, 0);
  const defaultEnd = new Date(roundedNow.getTime() + 60 * 60 * 1000);

  const toLocalDatetimeString = (d: Date) => {
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [startTime, setStartTime] = useState(toLocalDatetimeString(roundedNow));
  const [endTime, setEndTime] = useState(toLocalDatetimeString(defaultEnd));
  const [attendees, setAttendees] = useState('');
  const [addMeetLink, setAddMeetLink] = useState(true);

  // Helper: convert a datetime-local string to a proper ISO string that
  // includes the browser's local timezone offset (so the backend stores
  // the correct UTC equivalent of what the user typed).
  const toLocalISO = (localStr: string): string => {
    const d = new Date(localStr);
    // getTimezoneOffset() returns minutes WEST of UTC (negative for IST +5:30)
    const offsetMs = -d.getTimezoneOffset() * 60 * 1000;
    // Build offset string e.g. "+05:30"
    const sign = offsetMs >= 0 ? '+' : '-';
    const absMin = Math.abs(d.getTimezoneOffset());
    const hh = String(Math.floor(absMin / 60)).padStart(2, '0');
    const mm = String(absMin % 60).padStart(2, '0');
    const offsetStr = `${sign}${hh}:${mm}`;
    // Return ISO with offset so backend knows the exact UTC equivalent
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00${offsetStr}`;
  };

  const createMutation = useMutation({
    mutationFn: () => calendarApi.createEvent({
      title: title.trim(),
      description: description.trim(),
      start_time: toLocalISO(startTime),
      end_time: toLocalISO(endTime),
      attendees: attendees.split(',').map(a => a.trim()).filter(Boolean),
      add_meet_link: addMeetLink,
    }),
    onSuccess: () => {
      toast.success('✅ Event created successfully!');
      onCreated();
      onClose();
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail || 'Failed to create event';
      toast.error(`❌ ${detail}`);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) { toast.error('Title is required'); return; }
    if (new Date(startTime) >= new Date(endTime)) { toast.error('End time must be after start time'); return; }
    createMutation.mutate();
  };

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 z-50 flex items-center justify-center p-4"
        style={{ background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(6px)' }}
        onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
      >
        <motion.div
          initial={{ opacity: 0, scale: 0.95, y: 20 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.95, y: 20 }}
          transition={{ type: 'spring', damping: 20, stiffness: 300 }}
          className="glass-card w-full max-w-lg relative"
          style={{ background: 'linear-gradient(135deg, rgba(15,23,42,0.98), rgba(30,27,75,0.98))', border: '1px solid rgba(99,102,241,0.3)' }}
        >
          {/* Header */}
          <div className="flex items-center justify-between p-6 border-b border-white/10">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-indigo-500/20 flex items-center justify-center">
                <Calendar className="w-5 h-5 text-indigo-400" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-white">New Event</h2>
                <p className="text-xs text-slate-400">Schedule a meeting or event</p>
              </div>
            </div>
            <button onClick={onClose} className="p-2 rounded-lg hover:bg-slate-700/50 transition-colors">
              <X className="w-5 h-5 text-slate-400" />
            </button>
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            {/* Title */}
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">Event Title *</label>
              <input
                id="event-title"
                type="text"
                value={title}
                onChange={e => setTitle(e.target.value)}
                placeholder="e.g. Q4 Planning Meeting"
                className="input-field w-full"
                autoFocus
                required
              />
            </div>

            {/* Description */}
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">Description / Agenda</label>
              <textarea
                id="event-description"
                value={description}
                onChange={e => setDescription(e.target.value)}
                placeholder="Meeting agenda or notes..."
                rows={2}
                className="input-field w-full resize-none"
              />
            </div>

            {/* Time */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">Start Time *</label>
                <input
                  id="event-start"
                  type="datetime-local"
                  value={startTime}
                  onChange={e => setStartTime(e.target.value)}
                  className="input-field w-full text-sm"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">End Time *</label>
                <input
                  id="event-end"
                  type="datetime-local"
                  value={endTime}
                  onChange={e => setEndTime(e.target.value)}
                  className="input-field w-full text-sm"
                  required
                />
              </div>
            </div>

            {/* Attendees */}
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                Attendees <span className="text-slate-500 font-normal">(comma-separated emails)</span>
              </label>
              <input
                id="event-attendees"
                type="text"
                value={attendees}
                onChange={e => setAttendees(e.target.value)}
                placeholder="john@example.com, jane@example.com"
                className="input-field w-full"
              />
              <div className="mt-1.5 flex flex-wrap gap-2">
                <span className="flex items-center gap-1 text-xs text-blue-400">
                  <Mail className="w-3 h-3" /> Email invites sent via Google Calendar
                </span>
                <span className="text-xs text-slate-600">·</span>
                <span className="flex items-center gap-1 text-xs text-emerald-400">
                  <Phone className="w-3 h-3" /> WhatsApp sent if phone saved in Contacts
                </span>
              </div>
            </div>

            {/* Google Meet toggle */}
            <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-800/50 border border-white/5">
              <button
                type="button"
                onClick={() => setAddMeetLink(!addMeetLink)}
                className={clsx(
                  'relative w-10 h-6 rounded-full transition-colors flex-shrink-0',
                  addMeetLink ? 'bg-indigo-500' : 'bg-slate-600'
                )}
              >
                <span className={clsx(
                  'absolute top-1 w-4 h-4 rounded-full bg-white transition-transform shadow',
                  addMeetLink ? 'left-5' : 'left-1'
                )} />
              </button>
              <div>
                <p className="text-sm font-medium text-slate-200">Add Google Meet link</p>
                <p className="text-xs text-slate-500">Automatically generate a video conference link</p>
              </div>
              {addMeetLink && <span className="ml-auto text-lg">🎥</span>}
            </div>

            {/* Actions */}
            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                disabled={createMutation.isPending}
                className="flex-1 py-2.5 rounded-xl border border-white/10 text-slate-300 text-sm font-medium hover:bg-slate-700/50 transition-all"
              >
                Cancel
              </button>
              <button
                id="create-event-submit"
                type="submit"
                disabled={createMutation.isPending || !title.trim()}
                className="flex-1 btn-primary flex items-center justify-center gap-2 text-sm"
              >
                {createMutation.isPending ? (
                  <><Loader2 className="w-4 h-4 animate-spin" /> Creating...</>
                ) : (
                  <><Plus className="w-4 h-4" /> Create Event</>
                )}
              </button>
            </div>
          </form>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}

// ──────────────────────────────────────────────
// Meeting Card
// ──────────────────────────────────────────────
function MeetingCard({ meeting }: { meeting: Meeting }) {
  // The backend returns UTC ISO strings (e.g. "2026-06-18T09:30:00Z").
  // We convert to local time for display so the user sees the correct time.
  const start = new Date(meeting.start_time);
  const end = new Date(meeting.end_time);
  const duration = Math.round((end.getTime() - start.getTime()) / 60000);
  const status = meeting.status ?? 'confirmed';

  // Format in the user's local timezone
  const formatLocalTime = (d: Date) =>
    d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });

  return (
    <motion.div
      initial={{ opacity: 0, x: -10 }}
      animate={{ opacity: 1, x: 0 }}
      className="glass-card-hover p-4"
    >
      <div className="flex items-start gap-3">
        <div className="text-2xl shrink-0">{PLATFORM_ICONS[meeting.platform] || '📅'}</div>
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-white text-sm leading-tight">{meeting.title}</p>
          <div className="flex items-center gap-3 mt-1.5 flex-wrap">
            <span className="flex items-center gap-1 text-xs text-slate-400">
              <Clock className="w-3 h-3" />
              {formatLocalTime(start)} – {formatLocalTime(end)} ({duration}m)
            </span>
            <span className="flex items-center gap-1 text-xs text-slate-400">
              <Users className="w-3 h-3" /> {(meeting.attendees || []).length} attendees
            </span>
          </div>
          {meeting.agenda && (
            <div className="mt-2 text-xs text-slate-400 p-2 rounded-lg bg-slate-800/50 border border-white/5">
              <span className="font-medium text-slate-300">Agenda: </span>{meeting.agenda}
            </div>
          )}
          {/* Show attendee emails */}
          {meeting.attendees && meeting.attendees.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {meeting.attendees.slice(0, 4).map((a, i) => (
                <span key={i} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-slate-800/60 border border-white/5 text-xs text-slate-400">
                  <Mail className="w-2.5 h-2.5" /> {a.email}
                </span>
              ))}
              {meeting.attendees.length > 4 && (
                <span className="text-xs text-slate-500">+{meeting.attendees.length - 4} more</span>
              )}
            </div>
          )}
          {meeting.meeting_link && (
            <a
              href={meeting.meeting_link}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-500/15 border border-indigo-500/25 text-indigo-400 text-xs font-medium hover:bg-indigo-500/25 transition-colors"
              onClick={e => e.stopPropagation()}
            >
              <Video className="w-3.5 h-3.5" /> Join Meeting
            </a>
          )}
        </div>
        <div className={clsx(
          'px-2 py-1 rounded-lg text-xs font-medium shrink-0',
          status === 'confirmed' ? 'bg-emerald-500/20 text-emerald-400' :
          status === 'tentative' ? 'bg-amber-500/20 text-amber-400' :
          'bg-red-500/20 text-red-400'
        )}>
          {status}
        </div>
      </div>
    </motion.div>
  );
}

// ──────────────────────────────────────────────
// Main Calendar Page
// ──────────────────────────────────────────────
export function CalendarPage() {
  const queryClient = useQueryClient();
  const [daysAhead] = useState(7);
  const [selectedDate, setSelectedDate] = useState(new Date());
  const [view, setView] = useState<'list' | 'week'>('week');
  const [showCreateModal, setShowCreateModal] = useState(false);

  const { data: events = [], isLoading, error } = useQuery<Meeting[]>({
    queryKey: ['calendar-events', daysAhead],
    queryFn: () => calendarApi.getEvents(daysAhead),
    refetchInterval: 60000,
    retry: 1,
  });

  const { data: freeSlotsData } = useQuery({
    queryKey: ['free-slots'],
    queryFn: () => calendarApi.getFreeSlots(60, 5),
    retry: 1,
  });

  const weekStart = startOfWeek(selectedDate, { weekStartsOn: 1 });
  const weekDays = Array.from({ length: 7 }, (_, i) => addDays(weekStart, i));

  const getEventsForDay = (day: Date) =>
    events.filter((e) => isSameDay(new Date(e.start_time), day));

  const handleEventCreated = () => {
    queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
  };

  const handleSlotClick = (slot: { display: string; start: string; end: string }) => {
    setShowCreateModal(true);
  };

  return (
    <div className="space-y-6">
      {/* Create Event Modal */}
      {showCreateModal && (
        <CreateEventModal
          onClose={() => setShowCreateModal(false)}
          onCreated={handleEventCreated}
        />
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Calendar className="w-6 h-6 text-blue-400" /> Calendar
          </h1>
          <p className="text-slate-400 text-sm mt-0.5">
            {isLoading ? 'Loading events...' : `${events.length} events in next ${daysAhead} days`}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 p-1 rounded-xl bg-slate-800/50 border border-white/5">
            {(['list', 'week'] as const).map((v) => (
              <button
                key={v}
                id={`calendar-view-${v}`}
                onClick={() => setView(v)}
                className={clsx('px-3 py-1.5 rounded-lg text-xs font-medium transition-all',
                  view === v ? 'bg-indigo-500 text-white' : 'text-slate-400 hover:text-white')}
              >
                {v.charAt(0).toUpperCase() + v.slice(1)}
              </button>
            ))}
          </div>
          <button
            id="new-event-btn"
            onClick={() => setShowCreateModal(true)}
            className="btn-primary flex items-center gap-2 text-sm"
          >
            <Plus className="w-4 h-4" /> New Event
          </button>
        </div>
      </div>

      {/* Error banner */}
      {error && (
        <div className="flex items-center gap-3 p-4 rounded-xl bg-red-500/10 border border-red-500/25 text-red-400 text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>Failed to load calendar events. Your Google Calendar may not be connected yet.</span>
        </div>
      )}

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Main content */}
        <div className="lg:col-span-2 space-y-4">
          {view === 'week' && (
            <div className="glass-card p-4">
              {/* Week navigation */}
              <div className="flex items-center justify-between mb-4">
                <button
                  id="week-prev"
                  onClick={() => setSelectedDate(addDays(selectedDate, -7))}
                  className="p-2 rounded-lg hover:bg-slate-800 transition-colors"
                >
                  <ChevronLeft className="w-4 h-4 text-slate-400" />
                </button>
                <span className="text-sm font-semibold text-white">
                  {format(weekStart, 'MMM d')} – {format(addDays(weekStart, 6), 'MMM d, yyyy')}
                </span>
                <button
                  id="week-next"
                  onClick={() => setSelectedDate(addDays(selectedDate, 7))}
                  className="p-2 rounded-lg hover:bg-slate-800 transition-colors"
                >
                  <ChevronRight className="w-4 h-4 text-slate-400" />
                </button>
              </div>

              {/* Week grid */}
              <div className="grid grid-cols-7 gap-1">
                {weekDays.map((day) => {
                  const dayEvents = getEventsForDay(day);
                  const isToday = isSameDay(day, new Date());
                  return (
                    <div
                      key={day.toISOString()}
                      className="min-h-24 cursor-pointer group"
                      onClick={() => setShowCreateModal(true)}
                    >
                      <div className={clsx(
                        'text-center py-2 mb-1 rounded-lg text-xs transition-colors group-hover:bg-slate-700/30',
                        isToday ? 'bg-indigo-500/20 text-indigo-400 font-bold' : 'text-slate-500'
                      )}>
                        <div className="font-medium">{format(day, 'EEE')}</div>
                        <div className={clsx('text-lg font-bold mt-0.5',
                          isToday ? 'text-indigo-400' : 'text-slate-300')}>
                          {format(day, 'd')}
                        </div>
                      </div>
                      <div className="space-y-1">
                        {dayEvents.slice(0, 2).map((e) => (
                          <div key={e.id} className="p-1.5 rounded bg-indigo-500/15 border border-indigo-500/20 text-xs text-indigo-400 truncate">
                            {new Date(e.start_time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true })} {e.title}
                          </div>
                        ))}
                        {dayEvents.length > 2 && (
                          <div className="text-xs text-slate-500 text-center">+{dayEvents.length - 2} more</div>
                        )}
                        {dayEvents.length === 0 && (
                          <div className="hidden group-hover:flex items-center justify-center h-8 text-xs text-slate-600">
                            <Plus className="w-3 h-3" />
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Upcoming meetings list */}
          <div>
            <h3 className="text-sm font-semibold text-slate-300 mb-3 flex items-center gap-2">
              Upcoming Meetings
              {events.length > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-400 text-xs">{events.length}</span>
              )}
            </h3>
            {isLoading ? (
              <div className="space-y-3">
                {[...Array(3)].map((_, i) => <div key={i} className="glass-card h-20 shimmer" />)}
              </div>
            ) : events.length === 0 ? (
              <div className="text-center py-12 glass-card">
                <Calendar className="w-12 h-12 mx-auto mb-3 opacity-20 text-indigo-400" />
                <p className="text-slate-400 font-medium">No upcoming meetings</p>
                <p className="text-slate-500 text-sm mt-1">Click "New Event" to schedule one</p>
                <button
                  onClick={() => setShowCreateModal(true)}
                  className="mt-4 btn-primary text-sm flex items-center gap-2 mx-auto"
                >
                  <Plus className="w-4 h-4" /> Schedule Meeting
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                {events.map((event) => <MeetingCard key={event.id} meeting={event} />)}
              </div>
            )}
          </div>
        </div>

        {/* Right Sidebar */}
        <div className="space-y-4">
          {/* Quick Create */}
          <div className="glass-card p-5">
            <h3 className="font-semibold text-white mb-3 flex items-center gap-2">
              <Plus className="w-4 h-4 text-indigo-400" /> Quick Schedule
            </h3>
            <button
              id="quick-create-event"
              onClick={() => setShowCreateModal(true)}
              className="w-full py-3 rounded-xl border border-dashed border-indigo-500/30 text-indigo-400 text-sm hover:bg-indigo-500/10 hover:border-indigo-500/50 transition-all flex items-center justify-center gap-2"
            >
              <Calendar className="w-4 h-4" /> Create New Event
            </button>
          </div>

          {/* Free Slots sidebar */}
          <div className="glass-card p-5">
            <h3 className="font-semibold text-white mb-4 flex items-center gap-2">
              <Zap className="w-4 h-4 text-amber-400" /> Available Slots
            </h3>
            {(freeSlotsData as { free_slots?: { display: string; start: string; end: string }[] } | undefined)?.free_slots?.length ? (
              <div className="space-y-2">
                {(freeSlotsData as { free_slots: { display: string; start: string; end: string }[] }).free_slots.slice(0, 6).map((slot, i) => (
                  <button
                    key={i}
                    id={`free-slot-${i}`}
                    onClick={() => handleSlotClick(slot)}
                    className="w-full text-left p-3 rounded-xl bg-slate-800/50 border border-white/5 hover:border-indigo-500/30 transition-all text-xs text-slate-400 hover:text-indigo-400 group"
                  >
                    <div className="flex items-center justify-between">
                      <span>
                        <Clock className="w-3.5 h-3.5 inline mr-1.5 text-emerald-400" />
                        {slot.display}
                      </span>
                      <CheckCircle className="w-3.5 h-3.5 text-emerald-400 opacity-0 group-hover:opacity-100 transition-opacity" />
                    </div>
                  </button>
                ))}
              </div>
            ) : (
              <div className="text-center py-4">
                <p className="text-xs text-slate-500">No free slots found in next 5 days</p>
                <p className="text-xs text-slate-600 mt-1">Connect Google Calendar to see availability</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
