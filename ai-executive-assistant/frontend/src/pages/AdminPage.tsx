import { useQuery } from '@tanstack/react-query';
import { Shield, Users, Bot, Server } from 'lucide-react';
import { adminApi } from '../api/client';
import { format } from 'date-fns';

const AGENTS = [
  'Email Agent', 'Calendar Agent', 'Meeting Scheduler', 'Priority Agent',
  'Contact Agent', 'WhatsApp Agent', 'Reminder Agent', 'Task Agent',
  'Briefing Agent', 'Weekly Agent',
];

export function AdminPage() {
  const { data: users = [] } = useQuery({
    queryKey: ['admin-users'],
    queryFn: adminApi.getUsers,
    retry: false,
  });

  const { data: health } = useQuery({
    queryKey: ['system-health'],
    queryFn: adminApi.getSystemHealth,
    refetchInterval: 15000,
    retry: false,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Shield className="w-6 h-6 text-purple-400" /> Admin Panel
        </h1>
        <p className="text-slate-400 text-sm mt-0.5">System monitoring and user management</p>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* System Health */}
        <div className="glass-card p-6">
          <h3 className="font-semibold text-white mb-4 flex items-center gap-2">
            <Server className="w-4 h-4 text-emerald-400" /> System Health
          </h3>
          <div className="space-y-3">
            {[
              { label: 'API Server', status: 'healthy' },
              { label: 'Database', status: (health as Record<string, string>)?.database ?? 'checking' },
              { label: 'Redis Cache', status: (health as Record<string, string>)?.redis ?? 'checking' },
              { label: 'Celery Workers', status: 'active' },
            ].map((s) => (
              <div key={s.label} className="flex items-center justify-between">
                <span className="text-sm text-slate-300">{s.label}</span>
                <div className="flex items-center gap-2">
                  <div className={`w-2 h-2 rounded-full ${
                    s.status === 'connected' || s.status === 'healthy' || s.status === 'active'
                      ? 'bg-emerald-400'
                      : 'bg-amber-400'
                  }`} />
                  <span className="text-xs text-slate-400 capitalize">{s.status}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Agent Monitor */}
        <div className="glass-card p-6 lg:col-span-2">
          <h3 className="font-semibold text-white mb-4 flex items-center gap-2">
            <Bot className="w-4 h-4 text-indigo-400" /> Agent Monitor
          </h3>
          <div className="grid grid-cols-2 gap-2">
            {AGENTS.map((agent) => (
              <div key={agent} className="flex items-center gap-2 p-2.5 rounded-xl bg-slate-800/50 border border-white/5">
                <div className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" style={{ boxShadow: '0 0 6px rgba(52,211,153,0.8)' }} />
                <span className="text-xs text-slate-300 truncate">{agent}</span>
                <span className="ml-auto text-xs text-emerald-400 font-medium">Active</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Users Table */}
      <div className="glass-card p-6">
        <h3 className="font-semibold text-white mb-4 flex items-center gap-2">
          <Users className="w-4 h-4 text-blue-400" /> Users
        </h3>
        {(users as unknown[]).length === 0 ? (
          <p className="text-slate-400 text-sm">No users found or insufficient permissions</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-white/5">
                  <th className="text-left py-3 px-2 text-slate-400 font-medium text-xs">User</th>
                  <th className="text-left py-3 px-2 text-slate-400 font-medium text-xs">Email</th>
                  <th className="text-left py-3 px-2 text-slate-400 font-medium text-xs">Status</th>
                  <th className="text-left py-3 px-2 text-slate-400 font-medium text-xs">Last Login</th>
                </tr>
              </thead>
              <tbody>
                {(users as Array<Record<string, unknown>>).map((user) => (
                  <tr key={String(user.id)} className="border-b border-white/5 hover:bg-white/5 transition-colors">
                    <td className="py-3 px-2 text-white font-medium">{String(user.name ?? '—')}</td>
                    <td className="py-3 px-2 text-slate-300">{String(user.email ?? '')}</td>
                    <td className="py-3 px-2">
                      <span className={`px-2 py-0.5 rounded text-xs ${user.is_active ? 'bg-emerald-500/20 text-emerald-400' : 'bg-red-500/20 text-red-400'}`}>
                        {user.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-3 px-2 text-slate-400 text-xs">
                      {user.last_login ? format(new Date(String(user.last_login)), 'MMM d, h:mm a') : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
