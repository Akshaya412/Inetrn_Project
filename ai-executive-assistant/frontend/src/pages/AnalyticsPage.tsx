import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { BarChart3, TrendingUp, Mail, Calendar, CheckSquare, Clock } from 'lucide-react';
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, PieChart, Pie, Cell, Legend
} from 'recharts';
import { analyticsApi } from '../api/client';
import type { DashboardStats } from '../types';



const CustomTooltip = ({ active, payload, label }: any) => {
  if (active && payload?.length) {
    return (
      <div className="glass-card p-3 text-xs">
        <p className="text-text-muted mb-1">{label}</p>
        {payload.map((p: any, i: number) => (
          <p key={i} style={{ color: p.color }}>{p.name}: {p.value}</p>
        ))}
      </div>
    );
  }
  return null;
};

// Mock chart data (in production, use real API data)
const emailTrend = Array.from({ length: 14 }, (_, i) => ({
  day: `Day ${i + 1}`,
  received: Math.floor(Math.random() * 50 + 10),
  critical: Math.floor(Math.random() * 8),
  responded: Math.floor(Math.random() * 30 + 5),
}));

const categoryData = [
  { name: 'Critical', value: 12, color: '#f43f5e' },
  { name: 'High Priority', value: 34, color: '#f59e0b' },
  { name: 'Medium', value: 89, color: '#6366f1' },
  { name: 'Low', value: 56, color: '#10b981' },
  { name: 'Promotions', value: 145, color: '#8b5cf6' },
];

const meetingData = Array.from({ length: 7 }, (_, i) => ({
  day: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][i],
  hours: Math.floor(Math.random() * 6 + 1),
  meetings: Math.floor(Math.random() * 5 + 1),
}));

function MetricCard({ icon: Icon, label, value, trend, color }: any) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass-card-hover p-5"
    >
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center mb-3 ${color}`}>
        <Icon className="w-5 h-5" />
      </div>
      <p className="text-2xl font-bold text-white">{value}</p>
      <p className="text-sm text-slate-300 mt-1">{label}</p>
      {trend && (
        <p className={`text-xs mt-1 flex items-center gap-1 ${trend > 0 ? 'text-emerald-400' : 'text-red-400'}`}>
          <TrendingUp className="w-3 h-3" />
          {trend > 0 ? '+' : ''}{trend}% vs last week
        </p>
      )}
    </motion.div>
  );
}

export function AnalyticsPage() {
  const { data: stats } = useQuery<DashboardStats>({
    queryKey: ['dashboard-stats'],
    queryFn: analyticsApi.getDashboard,
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <BarChart3 className="w-6 h-6 text-purple-400" /> Analytics
        </h1>
        <p className="text-slate-400 text-sm mt-0.5">Productivity insights and email intelligence</p>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard icon={Mail} label="Emails Processed" value={stats?.total_emails ?? 0} trend={12} color="bg-indigo-500/20 text-indigo-400" />
        <MetricCard icon={Calendar} label="Meetings Attended" value={stats?.todays_meetings ?? 0} trend={-5} color="bg-blue-500/20 text-blue-400" />
        <MetricCard icon={CheckSquare} label="Tasks Completed" value={0} trend={18} color="bg-emerald-500/20 text-emerald-400" />
        <MetricCard icon={Clock} label="Avg Response Time" value="2.4h" trend={-15} color="bg-amber-500/20 text-amber-400" />
      </div>

      {/* Productivity Score */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        className="glass-card p-6"
        style={{ background: 'linear-gradient(135deg, rgba(99,102,241,0.15) 0%, rgba(6,182,212,0.05) 100%)', borderColor: 'rgba(99,102,241,0.2)' }}
      >
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-semibold text-white text-lg">Productivity Score</h3>
            <p className="text-slate-400 text-sm mt-1">Based on email response time, task completion, and meeting attendance</p>
          </div>
          <div className="text-right">
            <p className="text-5xl font-bold gradient-text">{stats?.productivity_score ?? 0}</p>
            <p className="text-slate-400 text-sm">/ 100</p>
          </div>
        </div>
        <div className="mt-4 h-2 bg-slate-800 rounded-full overflow-hidden">
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${stats?.productivity_score ?? 0}%` }}
            transition={{ duration: 1.5, delay: 0.3, ease: 'easeOut' }}
            className="h-full rounded-full"
            style={{ background: 'linear-gradient(90deg, #6366f1, #8b5cf6, #06b6d4)' }}
          />
        </div>
      </motion.div>

      {/* Charts Grid */}
      <div className="grid lg:grid-cols-2 gap-6">
        {/* Email Volume Trend */}
        <div className="glass-card p-6">
          <h3 className="font-semibold text-white mb-4">Email Volume (14 Days)</h3>
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={emailTrend}>
              <defs>
                <linearGradient id="emailGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#6366f1" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="critGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#f43f5e" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
              <XAxis dataKey="day" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis tick={{ fill: '#475569', fontSize: 11 }} />
              <Tooltip content={<CustomTooltip />} />
              <Area type="monotone" dataKey="received" name="Received" stroke="#6366f1" fill="url(#emailGrad)" strokeWidth={2} />
              <Area type="monotone" dataKey="critical" name="Critical" stroke="#f43f5e" fill="url(#critGrad)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* Email Categories Pie */}
        <div className="glass-card p-6">
          <h3 className="font-semibold text-white mb-4">Email Categories</h3>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie data={categoryData} cx="50%" cy="50%" innerRadius={50} outerRadius={80} paddingAngle={3} dataKey="value">
                {categoryData.map((entry, index) => (
                  <Cell key={index} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip content={<CustomTooltip />} />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: '12px', color: '#94a3b8' }} />
            </PieChart>
          </ResponsiveContainer>
        </div>

        {/* Meeting Hours */}
        <div className="glass-card p-6">
          <h3 className="font-semibold text-white mb-4">Meeting Hours This Week</h3>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={meetingData}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
              <XAxis dataKey="day" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis tick={{ fill: '#475569', fontSize: 11 }} />
              <Tooltip content={<CustomTooltip />} />
              <Bar dataKey="hours" name="Hours" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              <Bar dataKey="meetings" name="Meetings" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Response Time Trend */}
        <div className="glass-card p-6">
          <h3 className="font-semibold text-white mb-4">Response Time Trend (Hours)</h3>
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={emailTrend.map(d => ({ ...d, response_time: Math.random() * 5 + 0.5 }))}>
              <defs>
                <linearGradient id="respGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
              <XAxis dataKey="day" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis tick={{ fill: '#475569', fontSize: 11 }} />
              <Tooltip content={<CustomTooltip />} />
              <Area type="monotone" dataKey="response_time" name="Avg Response (h)" stroke="#10b981" fill="url(#respGrad)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
