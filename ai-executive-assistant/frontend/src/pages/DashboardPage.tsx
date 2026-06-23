import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import {
  Mail, Calendar, CheckSquare, AlertTriangle, TrendingUp,
  Bot, Zap, ArrowRight, Users, Star
} from 'lucide-react';
import { analyticsApi, agentsApi } from '../api/client';
import { useAuthStore } from '../stores';
import type { DashboardStats } from '../types';
import { formatDistanceToNow } from 'date-fns';

function StatCard({
  icon: Icon,
  label,
  value,
  sub,
  color,
  delay,
}: {
  icon: React.ElementType;
  label: string;
  value: string | number;
  sub?: string;
  color: string;
  delay: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay }}
      className="stat-card glass-card-hover"
    >
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${color}`}>
        <Icon className="w-5 h-5" />
      </div>
      <div>
        <p className="text-2xl font-bold text-text-primary">{value}</p>
        <p className="text-sm font-medium text-text-secondary">{label}</p>
        {sub && <p className="text-xs text-text-muted mt-0.5">{sub}</p>}
      </div>
    </motion.div>
  );
}

function AgentCard({ name, status, lastRun }: { name: string; status: string; lastRun?: string }) {
  return (
    <div className="flex items-center justify-between py-3 border-b border-border last:border-0">
      <div className="flex items-center gap-3">
        <div className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.8)]" />
        <span className="text-sm text-text-primary font-medium">{name}</span>
      </div>
      <div className="flex items-center gap-3">
        <span className="agent-badge running text-xs">{status}</span>
        {lastRun && (
          <span className="text-xs text-text-muted hidden sm:block">
            {formatDistanceToNow(new Date(lastRun), { addSuffix: true })}
          </span>
        )}
      </div>
    </div>
  );
}

const AGENTS = [
  'Email Agent', 'Calendar Agent', 'Meeting Scheduler',
  'Priority Agent', 'Task Agent', 'Reminder Agent',
  'Contact Agent', 'WhatsApp Agent', 'Briefing Agent', 'Weekly Agent',
];

export function DashboardPage() {
  const { user } = useAuthStore();

  const { data: stats } = useQuery<DashboardStats>({
    queryKey: ['dashboard-stats'],
    queryFn: analyticsApi.getDashboard,
    refetchInterval: 30000,
  });

  const { data: pendingActions } = useQuery({
    queryKey: ['pending-actions'],
    queryFn: agentsApi.getPendingActions,
    refetchInterval: 10000,
  });

  const statCards = [
    {
      icon: Mail, label: 'Total Emails', value: stats?.total_emails ?? '—',
      sub: `${stats?.critical_emails ?? 0} critical`,
      color: 'bg-accent-primary/20 text-accent-primary', delay: 0.1
    },
    {
      icon: AlertTriangle, label: 'Critical Emails', value: stats?.critical_emails ?? '—',
      sub: 'Need attention',
      color: 'bg-red-500/20 text-red-400', delay: 0.15
    },
    {
      icon: Calendar, label: "Today's Meetings", value: stats?.todays_meetings ?? '—',
      sub: 'Scheduled today',
      color: 'bg-blue-500/20 text-blue-400', delay: 0.2
    },
    {
      icon: CheckSquare, label: 'Pending Tasks', value: stats?.pending_tasks ?? '—',
      sub: `${stats?.overdue_tasks ?? 0} overdue`,
      color: 'bg-amber-500/20 text-amber-400', delay: 0.25
    },
    {
      icon: TrendingUp, label: 'Productivity Score', value: `${stats?.productivity_score ?? '—'}%`,
      sub: 'This week',
      color: 'bg-emerald-500/20 text-emerald-400', delay: 0.3
    },
    {
      icon: Bot, label: 'Agent Actions', value: pendingActions?.length ?? 0,
      sub: 'Pending approval',
      color: 'bg-purple-500/20 text-purple-400', delay: 0.35
    },
  ];

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';

  return (
    <div className="space-y-6">
      {/* Welcome Banner */}
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="relative overflow-hidden glass-card p-6"
        style={{
          background: 'linear-gradient(135deg, rgba(99,102,241,0.15) 0%, rgba(139,92,246,0.1) 50%, rgba(6,182,212,0.05) 100%)',
          borderColor: 'rgba(99,102,241,0.2)',
        }}
      >
        <div className="absolute top-0 right-0 w-64 h-64 bg-accent-primary/10 rounded-full blur-3xl -translate-y-1/2 translate-x-1/2" />
        <div className="relative">
          <h2 className="text-2xl font-bold text-text-primary mb-1">
            {greeting}, {user?.name?.split(' ')[0] || 'Executive'} 👋
          </h2>
          <p className="text-text-secondary">
            Your AI agents are actively monitoring {stats?.total_emails ?? 0} emails and {stats?.todays_meetings ?? 0} meetings today.
          </p>
          {(pendingActions?.length ?? 0) > 0 && (
            <div className="mt-3 inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500/15 border border-amber-500/25 text-amber-300 text-sm">
              <AlertTriangle className="w-4 h-4" />
              {pendingActions.length} agent action{pendingActions.length > 1 ? 's' : ''} need your approval
              <ArrowRight className="w-4 h-4" />
            </div>
          )}
        </div>
      </motion.div>

      {/* Stat Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {statCards.map((card) => (
          <StatCard key={card.label} {...card} />
        ))}
      </div>

      {/* Bottom Grid */}
      <div className="grid lg:grid-cols-2 gap-6">
        {/* Agent Status */}
        <motion.div
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ delay: 0.4 }}
          className="glass-card p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Bot className="w-5 h-5 text-accent-primary" />
              <h3 className="font-semibold text-text-primary">Agent Status</h3>
            </div>
            <span className="agent-badge running text-xs">All Active</span>
          </div>
          <div>
            {AGENTS.map((agent) => (
              <AgentCard
                key={agent}
                name={agent}
                status="active"
                lastRun={new Date(Date.now() - Math.random() * 3600000).toISOString()}
              />
            ))}
          </div>
        </motion.div>

        {/* Quick Actions & AI Suggestions */}
        <motion.div
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ delay: 0.5 }}
          className="space-y-4"
        >
          {/* Quick Actions */}
          <div className="glass-card p-6">
            <div className="flex items-center gap-2 mb-4">
              <Zap className="w-5 h-5 text-accent-amber" />
              <h3 className="font-semibold text-text-primary">Quick Actions</h3>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {[
                { label: 'Sync Emails', icon: Mail, color: 'text-accent-primary' },
                { label: 'Find Slot', icon: Calendar, color: 'text-blue-400' },
                { label: 'Daily Brief', icon: Star, color: 'text-amber-400' },
                { label: 'View Tasks', icon: CheckSquare, color: 'text-emerald-400' },
              ].map((action) => (
                <button
                  key={action.label}
                  className="flex items-center gap-2 p-3 rounded-xl bg-background-elevated border border-border hover:border-accent-primary/30 transition-all text-sm text-text-secondary hover:text-text-primary"
                >
                  <action.icon className={`w-4 h-4 ${action.color}`} />
                  {action.label}
                </button>
              ))}
            </div>
          </div>

          {/* AI Suggestions */}
          <div className="glass-card p-6">
            <div className="flex items-center gap-2 mb-4">
              <Bot className="w-5 h-5 text-accent-secondary" />
              <h3 className="font-semibold text-text-primary">AI Suggestions</h3>
            </div>
            <div className="space-y-3">
              {[
                { text: 'You have 3 unanswered emails from yesterday. Want me to draft replies?', action: 'Draft Replies', icon: Mail },
                { text: '2 meetings need agenda prep for tomorrow morning.', action: 'Prepare Agendas', icon: Calendar },
                { text: 'Contact "Sarah Chen" hasn\'t been reached in 45 days.', action: 'Send Follow-up', icon: Users },
              ].map((s, i) => (
                <div key={i} className="flex items-start gap-3 p-3 rounded-xl bg-background-elevated border border-border">
                  <s.icon className="w-4 h-4 text-accent-primary shrink-0 mt-0.5" />
                  <div className="flex-1 min-w-0">
                    <p className="text-xs text-text-secondary leading-relaxed">{s.text}</p>
                    <button className="mt-2 text-xs text-accent-primary font-medium hover:underline">{s.action} →</button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
