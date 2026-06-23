import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Users, Search, Star, Clock, Building, Mail, AlertCircle,
  Plus, X, Phone, Loader2, UserPlus
} from 'lucide-react';
import { contactsApi } from '../api/client';
import type { Contact } from '../types';
import { formatDistanceToNow } from 'date-fns';
import clsx from 'clsx';
import toast from 'react-hot-toast';

function RelationshipRing({ score }: { score: number }) {
  const color = score >= 80 ? 'text-emerald-400' : score >= 50 ? 'text-blue-400' : score >= 30 ? 'text-amber-400' : 'text-red-400';
  return (
    <div className={`text-lg font-bold ${color}`}>{score.toFixed(0)}</div>
  );
}

function ContactCard({ contact }: { contact: Contact }) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      className={clsx(
        'glass-card-hover p-5',
        contact.is_vip && 'border-amber-500/30',
        contact.is_dormant && 'opacity-70'
      )}
    >
      {/* Avatar and basic info */}
      <div className="flex items-start gap-4">
        <div className="relative shrink-0">
          {contact.photo_url ? (
            <img src={contact.photo_url} alt={contact.name} className="w-12 h-12 rounded-xl object-cover" />
          ) : (
            <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-accent-primary/30 to-accent-secondary/30 flex items-center justify-center border border-accent-primary/20">
              <span className="text-lg font-bold text-accent-primary">{contact.name?.[0] || '?'}</span>
            </div>
          )}
          {contact.is_vip && (
            <div className="absolute -top-1 -right-1 w-5 h-5 rounded-full bg-amber-500 flex items-center justify-center">
              <Star className="w-3 h-3 text-white" />
            </div>
          )}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <p className="font-semibold text-text-primary truncate">{contact.name}</p>
            {contact.follow_up_suggested && (
              <span className="px-1.5 py-0.5 rounded text-xs bg-blue-500/20 text-blue-400 border border-blue-500/20 shrink-0">Follow up</span>
            )}
          </div>
          {contact.position && (
            <p className="text-xs text-text-secondary mt-0.5">{contact.position}</p>
          )}
          {contact.company && (
            <p className="flex items-center gap-1 text-xs text-text-muted mt-0.5">
              <Building className="w-3 h-3" /> {contact.company}
            </p>
          )}
          <p className="flex items-center gap-1 text-xs text-text-muted mt-1">
            <Mail className="w-3 h-3" /> {contact.email}
          </p>
          {contact.phone && (
            <p className="flex items-center gap-1 text-xs text-emerald-400 mt-0.5">
              <Phone className="w-3 h-3" /> {contact.phone}
              <span className="text-xs text-text-muted ml-1">(WhatsApp enabled)</span>
            </p>
          )}
          {!contact.phone && (
            <p className="flex items-center gap-1 text-xs text-text-muted/50 mt-0.5 italic">
              <Phone className="w-3 h-3" /> No phone — WhatsApp notifications disabled
            </p>
          )}
        </div>

        {/* Relationship Score */}
        <div className="text-center shrink-0">
          <RelationshipRing score={contact.relationship_score} />
          <p className="text-xs text-text-muted">Score</p>
        </div>
      </div>

      {/* Last interaction */}
      <div className="mt-4 pt-3 border-t border-border flex items-center justify-between">
        <span className="flex items-center gap-1 text-xs text-text-muted">
          <Clock className="w-3 h-3" />
          {contact.last_interaction
            ? `Last contact ${formatDistanceToNow(new Date(contact.last_interaction), { addSuffix: true })}`
            : 'No interaction recorded'}
        </span>
        {contact.is_dormant && (
          <span className="flex items-center gap-1 text-xs text-amber-400">
            <AlertCircle className="w-3 h-3" /> Dormant
          </span>
        )}
      </div>
    </motion.div>
  );
}

// ──────────────────────────────────────────────
// Add Contact Modal
// ──────────────────────────────────────────────
interface AddContactModalProps {
  onClose: () => void;
  onAdded: () => void;
}

function AddContactModal({ onClose, onAdded }: AddContactModalProps) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [company, setCompany] = useState('');
  const [position, setPosition] = useState('');
  const [isVip, setIsVip] = useState(false);

  const createMutation = useMutation({
    mutationFn: () => contactsApi.create({
      name: name.trim(),
      email: email.trim(),
      phone: phone.trim() || undefined,
      company: company.trim() || undefined,
      position: position.trim() || undefined,
      is_vip: isVip,
    }),
    onSuccess: () => {
      toast.success('✅ Contact added successfully!');
      onAdded();
      onClose();
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail || 'Failed to add contact';
      toast.error(`❌ ${detail}`);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) { toast.error('Name is required'); return; }
    if (!email.trim()) { toast.error('Email is required'); return; }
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
          style={{ background: 'linear-gradient(135deg, rgba(15,23,42,0.98), rgba(5,46,22,0.98))', border: '1px solid rgba(52,211,153,0.3)' }}
        >
          {/* Header */}
          <div className="flex items-center justify-between p-6 border-b border-white/10">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-emerald-500/20 flex items-center justify-center">
                <UserPlus className="w-5 h-5 text-emerald-400" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-white">Add Contact</h2>
                <p className="text-xs text-slate-400">Add a contact with phone for WhatsApp notifications</p>
              </div>
            </div>
            <button onClick={onClose} className="p-2 rounded-lg hover:bg-slate-700/50 transition-colors">
              <X className="w-5 h-5 text-slate-400" />
            </button>
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            {/* Name + Email row */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">Full Name *</label>
                <input
                  id="contact-name"
                  type="text"
                  value={name}
                  onChange={e => setName(e.target.value)}
                  placeholder="Jane Doe"
                  className="input-field w-full"
                  autoFocus
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">Email Address *</label>
                <input
                  id="contact-email"
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  placeholder="jane@example.com"
                  className="input-field w-full"
                  required
                />
              </div>
            </div>

            {/* Phone — critical for WhatsApp */}
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1.5">
                📱 Phone Number <span className="text-emerald-400 font-normal">(required for WhatsApp notifications)</span>
              </label>
              <input
                id="contact-phone"
                type="tel"
                value={phone}
                onChange={e => setPhone(e.target.value)}
                placeholder="+919876543210 (include country code)"
                className="input-field w-full"
              />
              <p className="text-xs text-slate-500 mt-1">
                ℹ️ When you create a meeting with this attendee, they'll receive a WhatsApp notification if their phone is saved here.
              </p>
            </div>

            {/* Company + Position row */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">Company</label>
                <input
                  id="contact-company"
                  type="text"
                  value={company}
                  onChange={e => setCompany(e.target.value)}
                  placeholder="Acme Corp"
                  className="input-field w-full"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1.5">Position / Role</label>
                <input
                  id="contact-position"
                  type="text"
                  value={position}
                  onChange={e => setPosition(e.target.value)}
                  placeholder="CTO, Manager..."
                  className="input-field w-full"
                />
              </div>
            </div>

            {/* VIP Toggle */}
            <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-800/50 border border-white/5">
              <button
                type="button"
                onClick={() => setIsVip(!isVip)}
                className={clsx(
                  'relative w-10 h-6 rounded-full transition-colors flex-shrink-0',
                  isVip ? 'bg-amber-500' : 'bg-slate-600'
                )}
              >
                <span className={clsx(
                  'absolute top-1 w-4 h-4 rounded-full bg-white transition-transform shadow',
                  isVip ? 'left-5' : 'left-1'
                )} />
              </button>
              <div>
                <p className="text-sm font-medium text-slate-200">⭐ Mark as VIP</p>
                <p className="text-xs text-slate-500">VIP contacts get priority alerts</p>
              </div>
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
                id="add-contact-submit"
                type="submit"
                disabled={createMutation.isPending || !name.trim() || !email.trim()}
                className="flex-1 btn-primary flex items-center justify-center gap-2 text-sm"
              >
                {createMutation.isPending ? (
                  <><Loader2 className="w-4 h-4 animate-spin" /> Adding...</>
                ) : (
                  <><UserPlus className="w-4 h-4" /> Add Contact</>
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
// Main Contacts Page
// ──────────────────────────────────────────────
export function ContactsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'vip' | 'dormant' | 'followup'>('all');
  const [showAddModal, setShowAddModal] = useState(false);

  const { data: contacts = [], isLoading } = useQuery<Contact[]>({
    queryKey: ['contacts', search, filter],
    queryFn: () => contactsApi.list({
      search: search || undefined,
      is_vip: filter === 'vip' ? true : undefined,
      is_dormant: filter === 'dormant' ? true : undefined,
    }),
    refetchInterval: 120000,
  });

  const displayContacts = filter === 'followup'
    ? contacts.filter(c => c.follow_up_suggested)
    : contacts;

  const vipCount = contacts.filter(c => c.is_vip).length;
  const dormantCount = contacts.filter(c => c.is_dormant).length;
  const followupCount = contacts.filter(c => c.follow_up_suggested).length;
  const withPhoneCount = contacts.filter(c => c.phone).length;

  const handleContactAdded = () => {
    queryClient.invalidateQueries({ queryKey: ['contacts'] });
  };

  return (
    <div className="space-y-6">
      {/* Add Contact Modal */}
      {showAddModal && (
        <AddContactModal
          onClose={() => setShowAddModal(false)}
          onAdded={handleContactAdded}
        />
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <Users className="w-6 h-6 text-emerald-400" /> Contacts
          </h1>
          <p className="text-text-muted text-sm mt-0.5">{contacts.length} contacts · {withPhoneCount} with WhatsApp</p>
        </div>
        <button
          id="add-contact-btn"
          onClick={() => setShowAddModal(true)}
          className="btn-primary flex items-center gap-2 text-sm"
        >
          <Plus className="w-4 h-4" /> Add Contact
        </button>
      </div>

      {/* Stats Row */}
      <div className="grid grid-cols-5 gap-4">
        {[
          { label: 'Total', value: contacts.length, color: 'text-text-primary', bg: 'bg-background-elevated' },
          { label: 'VIP', value: vipCount, color: 'text-amber-400', bg: 'bg-amber-500/10' },
          { label: 'With Phone', value: withPhoneCount, color: 'text-emerald-400', bg: 'bg-emerald-500/10' },
          { label: 'Dormant', value: dormantCount, color: 'text-red-400', bg: 'bg-red-500/10' },
          { label: 'Follow Up', value: followupCount, color: 'text-blue-400', bg: 'bg-blue-500/10' },
        ].map((s) => (
          <div key={s.label} className={`glass-card p-4 ${s.bg} border-border`}>
            <p className={`text-2xl font-bold ${s.color}`}>{s.value}</p>
            <p className="text-xs text-text-muted">{s.label}</p>
          </div>
        ))}
      </div>

      {/* WhatsApp tip banner */}
      {withPhoneCount === 0 && contacts.length > 0 && (
        <div className="flex items-center gap-3 p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-sm">
          <Phone className="w-4 h-4 shrink-0 text-emerald-400" />
          <span>
            <strong>No phone numbers saved yet.</strong> Add phone numbers to contacts so they receive WhatsApp notifications when you schedule meetings with them.
            <button onClick={() => setShowAddModal(true)} className="ml-2 underline hover:no-underline">Add a contact →</button>
          </span>
        </div>
      )}

      {/* Search & Filters */}
      <div className="flex items-center gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-muted" />
          <input
            type="text"
            placeholder="Search contacts..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="input-field pl-10"
          />
        </div>
        <div className="flex items-center gap-1 p-1 rounded-xl bg-background-elevated border border-border">
          {(['all', 'vip', 'dormant', 'followup'] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-xs font-medium transition-all capitalize',
                filter === f ? 'bg-accent-primary text-white' : 'text-text-muted hover:text-text-primary'
              )}
            >
              {f === 'followup' ? 'Follow Up' : f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {/* Contacts Grid */}
      {isLoading ? (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {[...Array(6)].map((_, i) => <div key={i} className="glass-card h-40 shimmer" />)}
        </div>
      ) : displayContacts.length === 0 ? (
        <div className="text-center py-20 text-text-muted">
          <Users className="w-16 h-16 mx-auto mb-4 opacity-20" />
          <p className="text-lg font-medium mb-2">No contacts found</p>
          <p className="text-sm mb-6">Add contacts to send them WhatsApp meeting notifications</p>
          <button
            onClick={() => setShowAddModal(true)}
            className="btn-primary flex items-center gap-2 mx-auto text-sm"
          >
            <UserPlus className="w-4 h-4" /> Add Your First Contact
          </button>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {displayContacts.map((contact) => (
            <ContactCard key={contact.id} contact={contact} />
          ))}
        </div>
      )}
    </div>
  );
}
