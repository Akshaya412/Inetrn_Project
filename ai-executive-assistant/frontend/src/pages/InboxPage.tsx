import { useState, useEffect, useCallback } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Mail, RefreshCw, ChevronDown, ChevronUp,
  Star, AlertTriangle, CheckCircle, Send, Bot, Zap,
  Flame, TrendingUp, Minus, ArrowDown, Ban, X
} from 'lucide-react';
import { emailsApi } from '../api/client';
import type { Email } from '../types';
import { formatDistanceToNow } from 'date-fns';
import clsx from 'clsx';
import toast from 'react-hot-toast';

// ── Score → tier (mirrors backend score_to_category) ──────────────────────
function getScoreTier(score: number): 'critical' | 'high' | 'medium' | 'low' | 'spam' {
  if (score >= 90) return 'critical';
  if (score >= 70) return 'high';
  if (score >= 40) return 'medium';
  if (score >= 10) return 'low';
  return 'spam';
}

const TIER_CONFIG = {
  critical: { label: 'Critical',    color: 'text-red-400',    bg: 'bg-red-500/15',    border: 'border-red-500/30',    activeBg: 'bg-red-500',    dot: 'bg-red-500',    icon: <Flame      className="w-3.5 h-3.5" />, range: '90–100' },
  high:     { label: 'High',        color: 'text-orange-400', bg: 'bg-orange-500/15', border: 'border-orange-500/30', activeBg: 'bg-orange-500', dot: 'bg-orange-500', icon: <TrendingUp  className="w-3.5 h-3.5" />, range: '70–89'  },
  medium:   { label: 'Medium',      color: 'text-amber-400',  bg: 'bg-amber-500/15',  border: 'border-amber-500/30',  activeBg: 'bg-amber-500',  dot: 'bg-amber-400',  icon: <Minus       className="w-3.5 h-3.5" />, range: '40–69'  },
  low:      { label: 'Low',         color: 'text-slate-400',  bg: 'bg-slate-500/15',  border: 'border-slate-500/30',  activeBg: 'bg-slate-500',  dot: 'bg-slate-400',  icon: <ArrowDown   className="w-3.5 h-3.5" />, range: '10–39'  },
  spam:     { label: 'Spam / Promo',color: 'text-slate-600',  bg: 'bg-slate-800/50',  border: 'border-slate-700/30',  activeBg: 'bg-slate-600',  dot: 'bg-slate-600',  icon: <Ban         className="w-3.5 h-3.5" />, range: '0–9'    },
} as const;
type TierKey = keyof typeof TIER_CONFIG;

function PriorityBadge({ score }: { score: number }) {
  const tier = getScoreTier(score);
  const cfg = TIER_CONFIG[tier];
  return (
    <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-semibold border', cfg.color, cfg.bg, cfg.border)}>
      {cfg.icon}{cfg.label} · {score.toFixed(0)}
    </span>
  );
}

// ── Reply Modal ─────────────────────────────────────────────────────────────
// Extracts bare email address from "Name <email@domain>" or plain "email@domain"
function extractEmail(raw: string): string {
  const m = raw.match(/<([^>]+)>/);
  return m ? m[1].trim() : raw.trim();
}

interface ReplyModalProps {
  email: Email;
  initialBody?: string; // pre-fill with an AI suggestion if the user clicked one
  onClose: () => void;
}

function ReplyModal({ email, initialBody = '', onClose }: ReplyModalProps) {
  const [body, setBody] = useState(initialBody);
  const toAddress = extractEmail(email.sender || '');
  const subject   = email.subject?.startsWith('Re:') ? email.subject : `Re: ${email.subject}`;

  const replyMutation = useMutation({
    mutationFn: () => emailsApi.reply(email.id, 'custom', body),
    onSuccess: () => { toast.success('✅ Reply sent!'); onClose(); },
    onError: (err: any) => toast.error(`❌ ${err?.response?.data?.detail || 'Failed to send reply'}`),
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm"
      onClick={onClose}
    >
      <motion.div
        initial={{ opacity: 0, scale: 0.95, y: 20 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.95, y: 20 }}
        onClick={e => e.stopPropagation()}
        className="w-full max-w-2xl bg-background-card border border-border rounded-2xl shadow-2xl flex flex-col max-h-[90vh]"
      >
        {/* ── Header ── */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-border shrink-0">
          <h3 className="font-semibold text-text-primary flex items-center gap-2">
            <Send className="w-4 h-4 text-accent-primary" /> Compose Reply
          </h3>
          <button onClick={onClose} className="text-text-muted hover:text-text-primary transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="overflow-y-auto flex-1 px-5 py-4 space-y-4">
          {/* ── To / Subject fields ── */}
          <div className="space-y-2">
            <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-background-elevated border border-border">
              <span className="text-xs font-semibold text-text-muted w-12 shrink-0">To</span>
              <span className="text-sm text-text-primary truncate">{toAddress}</span>
            </div>
            <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-background-elevated border border-border">
              <span className="text-xs font-semibold text-text-muted w-12 shrink-0">Subject</span>
              <span className="text-sm text-text-secondary truncate">{subject}</span>
            </div>
          </div>

          {/* ── AI Summary of original email ── */}
          {email.summary && (
            <div className="rounded-xl bg-accent-primary/5 border border-accent-primary/15 p-3 space-y-2">
              <p className="text-xs font-semibold text-accent-primary flex items-center gap-1.5">
                <Bot className="w-3.5 h-3.5" /> AI Summary of the original email
              </p>
              <p className="text-xs text-text-secondary leading-relaxed">{email.summary.one_line}</p>
              {email.summary.action_items && email.summary.action_items.length > 0 && (
                <div className="pt-1 border-t border-accent-primary/10">
                  <p className="text-xs font-medium text-text-muted mb-1">Action items:</p>
                  <ul className="space-y-0.5">
                    {email.summary.action_items.map((item, i) => (
                      <li key={i} className="text-xs text-text-secondary flex items-start gap-1.5">
                        <span className="text-accent-primary mt-0.5">→</span>{item}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* ── Original email snippet ── */}
          {(email.body_text || email.snippet) && (
            <details className="group">
              <summary className="text-xs text-text-muted cursor-pointer hover:text-text-secondary select-none flex items-center gap-1">
                <ChevronDown className="w-3 h-3 group-open:rotate-180 transition-transform" />
                Original message
              </summary>
              <div className="mt-2 px-3 py-2 rounded-lg bg-background-elevated border-l-2 border-border text-xs text-text-muted whitespace-pre-wrap max-h-32 overflow-y-auto leading-relaxed">
                {(email.body_text || email.snippet || '').slice(0, 800)}
                {(email.body_text || email.snippet || '').length > 800 ? '…' : ''}
              </div>
            </details>
          )}

          {/* ── AI suggestion chips — click to fill textarea ── */}
          {email.summary && (email.summary.reply_executive || email.summary.reply_formal || email.summary.reply_casual) && (
            <div>
              <p className="text-xs font-semibold text-text-muted mb-2 flex items-center gap-1.5">
                <Bot className="w-3 h-3" /> AI draft suggestions — click to use
              </p>
              <div className="grid grid-cols-3 gap-2">
                {([
                  { key: 'reply_executive' as const, label: '⚡ Executive', desc: 'Short, decisive, 2–3 lines' },
                  { key: 'reply_formal'    as const, label: '👔 Formal',    desc: 'Professional, detailed'   },
                  { key: 'reply_casual'   as const, label: '💬 Casual',    desc: 'Friendly, conversational'  },
                ] as const).map(({ key, label, desc }) => {
                  const text = email.summary?.[key];
                  if (!text) return null;
                  return (
                    <button
                      key={key}
                      onClick={() => setBody(text)}
                      className={clsx(
                        'p-2.5 rounded-lg border text-left transition-all group',
                        body === text
                          ? 'border-accent-primary/50 bg-accent-primary/10'
                          : 'border-border bg-background-elevated hover:border-accent-primary/30'
                      )}
                    >
                      <span className="block text-xs font-semibold text-text-primary group-hover:text-accent-primary mb-0.5">{label}</span>
                      <span className="block text-[10px] text-text-muted mb-1">{desc}</span>
                      <span className="block text-[10px] text-text-secondary opacity-60 line-clamp-2">{text.slice(0, 60)}…</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* ── Reply textarea ── */}
          <div>
            <p className="text-xs font-semibold text-text-muted mb-1.5">Your reply</p>
            <textarea
              value={body}
              onChange={e => setBody(e.target.value)}
              rows={6}
              autoFocus
              placeholder="Write your reply here, or click one of the AI suggestions above to start from a draft…"
              className="w-full px-3 py-2.5 rounded-xl bg-background-elevated border border-border text-text-primary text-sm placeholder:text-text-muted focus:outline-none focus:border-accent-primary/50 resize-none"
            />
          </div>
        </div>

        {/* ── Footer ── */}
        <div className="flex items-center justify-end gap-2 px-5 py-4 border-t border-border shrink-0">
          <button onClick={onClose} className="px-4 py-2 rounded-lg text-sm text-text-muted hover:text-text-primary transition-colors">
            Cancel
          </button>
          <button
            onClick={() => replyMutation.mutate()}
            disabled={!body.trim() || replyMutation.isPending}
            className="flex items-center gap-2 px-5 py-2 rounded-lg bg-accent-primary text-white text-sm font-medium hover:bg-accent-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
          >
            <Send className="w-3.5 h-3.5" />
            {replyMutation.isPending ? 'Sending…' : 'Send Reply'}
          </button>
        </div>
      </motion.div>
    </div>
  );
}

// ── Email Card ──────────────────────────────────────────────────────────────
function EmailCard({ email }: { email: Email }) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const [starred, setStarred] = useState(!!email.is_starred);
  const [replyOpen, setReplyOpen] = useState(false);
  const [replyInitialBody, setReplyInitialBody] = useState('');
  const tier = getScoreTier(email.priority_score);
  const cfg  = TIER_CONFIG[tier];

  const starMutation = useMutation({
    mutationFn: () => emailsApi.star(email.id),
    onMutate: () => setStarred(s => !s),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['emails'] }),
    onError: () => { setStarred(s => !s); toast.error('Failed to update star'); },
  });

  const openReply = useCallback((body: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setReplyInitialBody(body);
    setReplyOpen(true);
  }, []);

  const openBlankReply = useCallback((e: React.MouseEvent) => {
    e.stopPropagation();
    setReplyInitialBody('');
    setReplyOpen(true);
  }, []);

  return (
    <>
      <motion.div
        layout
        className={clsx(
          'glass-card-hover overflow-hidden cursor-pointer border-l-2',
          cfg.border.replace('border-', 'border-l-'),
          email.is_read ? 'opacity-80' : 'opacity-100',
        )}
        onClick={() => setExpanded(!expanded)}
      >
        <div className="p-4">
          <div className="flex items-start gap-3">
            <div className="flex flex-col items-center gap-1 shrink-0 mt-1.5">
              <div className={clsx('w-2.5 h-2.5 rounded-full', cfg.dot)} />
            </div>

            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                {!email.is_read && <div className="w-2 h-2 rounded-full bg-accent-primary shrink-0" />}
                <span className="text-sm font-semibold text-text-primary truncate flex-1">{email.subject}</span>
                <PriorityBadge score={email.priority_score} />
              </div>
              <div className="flex items-center gap-2 mt-1">
                <span className="text-xs text-text-secondary truncate">{email.sender}</span>
                <span className="text-xs text-text-muted">·</span>
                <span className="text-xs text-text-muted whitespace-nowrap">
                  {email.received_at ? formatDistanceToNow(new Date(email.received_at), { addSuffix: true }) : '—'}
                </span>
              </div>

              {/* AI one-line summary */}
              {email.summary?.one_line ? (
                <div className="mt-2 flex items-start gap-2 p-2 rounded-lg bg-accent-primary/5 border border-accent-primary/10">
                  <Bot className="w-3.5 h-3.5 text-accent-primary shrink-0 mt-0.5" />
                  <p className="text-xs text-text-secondary">{email.summary.one_line}</p>
                </div>
              ) : email.snippet ? (
                <p className="mt-1.5 text-xs text-text-muted line-clamp-2">{email.snippet}</p>
              ) : null}
            </div>

            {/* Star button */}
            <button
              onClick={e => { e.stopPropagation(); starMutation.mutate(); }}
              title={starred ? 'Remove star' : 'Star this email'}
              className={clsx('shrink-0 transition-colors p-1 rounded-md hover:bg-white/5', starred ? 'text-yellow-400' : 'text-text-muted hover:text-yellow-400')}
            >
              <Star className={clsx('w-4 h-4', starred && 'fill-current')} />
            </button>

            {expanded ? <ChevronUp className="w-4 h-4 text-text-muted shrink-0 mt-1" /> : <ChevronDown className="w-4 h-4 text-text-muted shrink-0 mt-1" />}
          </div>
        </div>

        {/* Expanded section */}
        <AnimatePresence>
          {expanded && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-hidden"
            >
              <div className="px-4 pb-4 pt-0 border-t border-border space-y-4">

                {/* Action Items */}
                {email.summary?.action_items && email.summary.action_items.length > 0 && (
                  <div className="pt-3">
                    <p className="text-xs font-semibold text-text-secondary mb-2 flex items-center gap-1.5">
                      <CheckCircle className="w-3.5 h-3.5 text-emerald-400" /> Action Items
                    </p>
                    <ul className="space-y-1">
                      {email.summary.action_items.map((item, i) => (
                        <li key={i} className="text-xs text-text-secondary flex items-start gap-2">
                          <span className="text-accent-primary font-bold mt-0.5">→</span> {item}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* AI Reply Suggestions — click a card to open compose pre-filled */}
                {email.summary?.reply_executive && (
                  <div>
                    <p className="text-xs font-semibold text-text-secondary mb-2 flex items-center gap-1.5">
                      <Bot className="w-3.5 h-3.5 text-accent-primary" /> AI Reply Drafts
                      <span className="font-normal text-text-muted">— click to open compose with that draft</span>
                    </p>
                    <div className="grid grid-cols-3 gap-2">
                      {([
                        { key: 'reply_executive' as const, label: '⚡ Executive', desc: 'Short & decisive' },
                        { key: 'reply_formal'    as const, label: '👔 Formal',    desc: 'Professional'     },
                        { key: 'reply_casual'   as const, label: '💬 Casual',    desc: 'Friendly tone'     },
                      ] as const).map(({ key, label, desc }) => {
                        const text = email.summary?.[key];
                        if (!text) return null;
                        return (
                          <button
                            key={key}
                            onClick={e => openReply(text, e)}
                            className="p-2.5 rounded-lg bg-background-elevated border border-border text-xs hover:border-accent-primary/40 transition-all text-left group"
                          >
                            <span className="font-semibold block text-text-primary group-hover:text-accent-primary mb-0.5">{label}</span>
                            <span className="text-[10px] text-text-muted block mb-1">{desc}</span>
                            <span className="text-text-secondary opacity-60 line-clamp-2">{text.slice(0, 70)}…</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Bottom action bar */}
                <div className="flex gap-2 flex-wrap pt-1">
                  <button
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-accent-primary/15 border border-accent-primary/25 text-accent-primary text-xs font-medium hover:bg-accent-primary/25 transition-colors"
                    onClick={openBlankReply}
                  >
                    <Send className="w-3.5 h-3.5" /> Compose Reply
                  </button>
                  {!email.summary?.reply_executive && (
                    <p className="flex items-center gap-1 text-xs text-text-muted self-center">
                      <Bot className="w-3 h-3" /> No AI drafts yet — sync inbox to generate them
                    </p>
                  )}
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>

      {/* Reply modal */}
      <AnimatePresence>
        {replyOpen && (
          <ReplyModal
            email={email}
            initialBody={replyInitialBody}
            onClose={() => setReplyOpen(false)}
          />
        )}
      </AnimatePresence>
    </>
  );
}

// ── Category Tab ────────────────────────────────────────────────────────────
function CategoryTab({ tier, label, count, isActive, onClick }: {
  tier: TierKey | 'all'; label: string; count?: number; isActive: boolean; onClick: () => void;
}) {
  const cfg = tier !== 'all' ? TIER_CONFIG[tier] : null;
  return (
    <button
      onClick={onClick}
      className={clsx(
        'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all whitespace-nowrap',
        isActive
          ? tier === 'all' ? 'bg-accent-primary text-white shadow-glow' : `${cfg?.activeBg} text-white shadow-sm`
          : 'text-text-muted hover:text-text-primary'
      )}
    >
      {cfg && !isActive && <span className={clsx('w-1.5 h-1.5 rounded-full', cfg.dot)} />}
      {label}
      {count !== undefined && count > 0 && (
        <span className={clsx('px-1.5 py-0.5 rounded-full text-xs', isActive ? 'bg-white/20' : 'bg-slate-700/60 text-slate-400')}>
          {count}
        </span>
      )}
    </button>
  );
}

// ── Main InboxPage ──────────────────────────────────────────────────────────
type ActiveCategory = 'all' | TierKey;

const ALL_CATEGORY_FILTERS = [
  { tier: 'all'      as const, label: 'All',        apiCat: undefined          },
  { tier: 'critical' as const, label: '🔴 Critical', apiCat: 'critical'         },
  { tier: 'high'     as const, label: '🟠 High',     apiCat: 'high_priority'    },
  { tier: 'medium'   as const, label: '🟡 Medium',   apiCat: 'medium_priority'  },
  { tier: 'low'      as const, label: '⬇ Low',      apiCat: 'low_priority'     },
  { tier: 'spam'     as const, label: '🚫 Spam',     apiCat: 'spam'             },
];

export function InboxPage() {
  const [activeTab, setActiveTab] = useState<ActiveCategory>('all');
  const currentFilter = ALL_CATEGORY_FILTERS.find(f => f.tier === activeTab)!;

  const { data: emails = [], isLoading, refetch } = useQuery<Email[]>({
    queryKey: ['emails', activeTab],
    queryFn: () => emailsApi.list({ category: currentFilter.apiCat, limit: 100 }),
    refetchInterval: 60000,
  });

  const { data: allEmails = [] } = useQuery<Email[]>({
    queryKey: ['emails-all-count'],
    queryFn: () => emailsApi.list({ limit: 500 }),
    refetchInterval: 120000,
    staleTime: 30000,
  });

  const counts = {
    all:      allEmails.length,
    critical: allEmails.filter(e => e.priority_score >= 90).length,
    high:     allEmails.filter(e => e.priority_score >= 70 && e.priority_score < 90).length,
    medium:   allEmails.filter(e => e.priority_score >= 40 && e.priority_score < 70).length,
    low:      allEmails.filter(e => e.priority_score >= 10 && e.priority_score < 40).length,
    spam:     allEmails.filter(e => e.priority_score < 10).length,
  };

  useEffect(() => {
    emailsApi.rescore().then(r => { if (r?.updated > 0) refetch(); }).catch(() => {});
  }, []); // eslint-disable-line

  const syncMutation = useMutation({
    mutationFn: emailsApi.sync,
    onSuccess: async (data) => {
      const total = data?.email_count || 0;
      const saved = data?.saved_count ?? 0;
      if (total === 0)      toast.success('📭 No recent emails found in Gmail (last 30 days)');
      else if (saved === 0) toast.success(`✅ ${total} emails fetched — inbox already up to date`);
      else                  toast.success(`🤖 Synced ${total} emails (${saved} new) — AI enrichment running`);
      refetch();
      try { await emailsApi.rescore(); refetch(); } catch { /* best-effort */ }
      setTimeout(() => refetch(), 5000);
      setTimeout(() => refetch(), 15000);
      setTimeout(() => refetch(), 30000);
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail || 'Email sync failed';
      toast.error(err?.response?.status === 401 ? `🔑 ${detail}` : `❌ ${detail}`);
    },
  });

  const rescoreMutation = useMutation({
    mutationFn: emailsApi.rescore,
    onSuccess: (data) => {
      if (data?.updated > 0) { toast.success(`⚡ Re-scored ${data.updated} emails`); refetch(); }
      else                     toast.success('✅ Scores already up to date');
    },
    onError: () => toast.error('❌ Failed to re-score emails'),
  });

  const sortedEmails = [...emails].sort((a, b) => b.priority_score - a.priority_score);
  const tierInfo = activeTab !== 'all' ? TIER_CONFIG[activeTab] : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <Mail className="w-6 h-6 text-accent-primary" /> Inbox Intelligence
          </h1>
          <p className="text-text-muted text-sm mt-0.5">
            {allEmails.length} emails — sorted by AI priority score · star or reply from any email
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => rescoreMutation.mutate()} disabled={rescoreMutation.isPending}
            title="Re-score all emails and fix category/score mismatches"
            className="btn-secondary flex items-center gap-2 text-sm">
            <Zap className={`w-4 h-4 ${rescoreMutation.isPending ? 'animate-pulse' : ''}`} />
            {rescoreMutation.isPending ? 'Fixing…' : 'Fix Scores'}
          </button>
          <button onClick={() => syncMutation.mutate()} disabled={syncMutation.isPending} className="btn-primary flex items-center gap-2">
            <RefreshCw className={`w-4 h-4 ${syncMutation.isPending ? 'animate-spin' : ''}`} />
            {syncMutation.isPending ? 'Syncing…' : 'Sync Emails'}
          </button>
        </div>
      </div>

      {/* Priority Legend Strip */}
      <div className="grid grid-cols-5 gap-2">
        {(Object.entries(TIER_CONFIG) as [TierKey, typeof TIER_CONFIG[TierKey]][]).map(([tier, cfg]) => (
          <button key={tier} onClick={() => setActiveTab(tier)}
            className={clsx('p-3 rounded-xl border text-left transition-all',
              activeTab === tier ? `${cfg.bg} ${cfg.border} shadow-sm` : 'bg-background-elevated border-border hover:border-white/10')}>
            <div className={clsx('flex items-center gap-1.5 text-xs font-semibold mb-1', cfg.color)}>
              {cfg.icon} {cfg.label}
            </div>
            <div className="text-xl font-bold text-white">{counts[tier]}</div>
            <div className="text-xs text-slate-600 mt-0.5">Score {cfg.range}</div>
          </button>
        ))}
      </div>

      {/* Tab Bar */}
      <div className="flex items-center gap-1 p-1 rounded-xl bg-background-elevated border border-border flex-wrap">
        {ALL_CATEGORY_FILTERS.map(({ tier, label }) => (
          <CategoryTab key={tier} tier={tier} label={tier === 'all' ? 'All' : label}
            count={counts[tier]} isActive={activeTab === tier} onClick={() => setActiveTab(tier)} />
        ))}
      </div>

      {/* Active tier info strip */}
      {tierInfo && (
        <div className={clsx('flex items-center gap-3 px-4 py-2.5 rounded-xl border text-sm', tierInfo.bg, tierInfo.border, tierInfo.color)}>
          {tierInfo.icon}
          <span className="font-medium">{tierInfo.label} Priority</span>
          <span className="text-slate-500 font-normal">· Score {tierInfo.range} ·</span>
          <span>{sortedEmails.length} email{sortedEmails.length !== 1 ? 's' : ''} in this tier</span>
          {activeTab === 'critical' && (
            <span className="ml-auto flex items-center gap-1 text-red-400 font-medium">
              <AlertTriangle className="w-3.5 h-3.5" /> Requires immediate attention
            </span>
          )}
        </div>
      )}

      {/* Email List */}
      {isLoading ? (
        <div className="space-y-3">{[...Array(5)].map((_, i) => <div key={i} className="glass-card p-4 h-24 shimmer" />)}</div>
      ) : sortedEmails.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-text-muted glass-card">
          <Mail className="w-16 h-16 mb-4 opacity-20" />
          <p className="font-medium">{activeTab === 'all' ? 'No emails found' : `No ${tierInfo?.label ?? ''} priority emails`}</p>
          <p className="text-sm mt-1 text-text-muted/70">
            {activeTab === 'all' ? 'Sync your inbox to get started' : `Emails scoring ${tierInfo?.range ?? ''} will appear here`}
          </p>
          {activeTab === 'all' && (
            <button onClick={() => syncMutation.mutate()} disabled={syncMutation.isPending}
              className="mt-4 btn-primary text-sm flex items-center gap-2">
              <RefreshCw className={`w-4 h-4 ${syncMutation.isPending ? 'animate-spin' : ''}`} />
              Sync Inbox Now
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {sortedEmails.map(email => <EmailCard key={email.id} email={email} />)}
        </div>
      )}
    </div>
  );
}
