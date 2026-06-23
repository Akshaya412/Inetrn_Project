import { useState, useEffect } from 'react';
import { authApi, notificationsApi } from '../api/client';
import { NavLink, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  LayoutDashboard, Inbox, Calendar, Users, CheckSquare,
  BarChart3, Settings, Shield, LogOut, Bell, Zap,
  ChevronLeft, ChevronRight, Bot
} from 'lucide-react';
import { useAuthStore, useNotificationStore, useUIStore, useAgentStore } from '../stores';
import { NotificationPanel } from './NotificationPanel';
import { AgentApprovalModal } from './AgentApprovalModal';
import { useWebSocket } from '../hooks/useWebSocket';

const navItems = [
  { path: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { path: '/inbox', icon: Inbox, label: 'Inbox' },
  { path: '/calendar', icon: Calendar, label: 'Calendar' },
  { path: '/contacts', icon: Users, label: 'Contacts' },
  { path: '/tasks', icon: CheckSquare, label: 'Tasks' },
  { path: '/analytics', icon: BarChart3, label: 'Analytics' },
];

const bottomNavItems = [
  { path: '/admin', icon: Shield, label: 'Admin' },
  { path: '/settings', icon: Settings, label: 'Settings' },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout, isAuthenticated, setUser } = useAuthStore();
  const { unreadCount, notificationPanelOpen, setNotificationPanelOpen } = {
    ...useNotificationStore(),
    ...useUIStore(),
    setNotificationPanelOpen: useUIStore((s) => s.setNotificationPanelOpen),
    notificationPanelOpen: useUIStore((s) => s.notificationPanelOpen),
  };
  const { pendingActions } = useAgentStore();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [approvalOpen, setApprovalOpen] = useState(false);
  const navigate = useNavigate();

  // Load profile if we have tokens but no user (e.g. page refresh)
  useEffect(() => {
    if (isAuthenticated && !user) {
      authApi.getMe().then(setUser).catch(() => logout());
    }
  }, [isAuthenticated, user, setUser, logout]);

  // Load notifications from DB on mount so panel shows notifications after page refresh
  const { setNotifications } = useNotificationStore();
  useEffect(() => {
    if (isAuthenticated) {
      notificationsApi.list(false).then((ns) => {
        if (Array.isArray(ns) && ns.length > 0) {
          setNotifications(ns);
        }
      }).catch(() => {});
    }
  }, [isAuthenticated, setNotifications]);

  // Connect WebSocket for real-time updates
  useWebSocket(user?.id ?? null);

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="flex h-screen overflow-hidden bg-background">
      {/* Sidebar */}
      <motion.aside
        animate={{ width: sidebarCollapsed ? 72 : 240 }}
        transition={{ duration: 0.3, ease: 'easeInOut' }}
        className="flex flex-col border-r border-border bg-background-secondary relative shrink-0"
      >
        {/* Logo */}
        <div className="flex items-center gap-3 px-4 py-5 border-b border-border">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-accent-primary to-accent-secondary flex items-center justify-center shrink-0 shadow-glow">
            <Bot className="w-5 h-5 text-white" />
          </div>
          <AnimatePresence>
            {!sidebarCollapsed && (
              <motion.div
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -10 }}
                transition={{ duration: 0.2 }}
              >
                <p className="text-sm font-bold text-text-primary leading-tight">AI Executive</p>
                <p className="text-xs text-text-muted">Assistant</p>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* Nav items */}
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {navItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === '/'}
              className={({ isActive }) =>
                `nav-item ${isActive ? 'active' : ''} ${sidebarCollapsed ? 'justify-center' : ''}`
              }
              title={sidebarCollapsed ? item.label : undefined}
            >
              <item.icon className="w-5 h-5 shrink-0" />
              <AnimatePresence>
                {!sidebarCollapsed && (
                  <motion.span
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.15 }}
                  >
                    {item.label}
                  </motion.span>
                )}
              </AnimatePresence>
            </NavLink>
          ))}

          {/* Agent status indicator */}
          <div className={`mt-4 px-3 py-3 rounded-xl bg-accent-primary/10 border border-accent-primary/20 ${sidebarCollapsed ? 'text-center' : ''}`}>
            <div className={`flex items-center gap-2 ${sidebarCollapsed ? 'justify-center' : ''}`}>
              <div className="pulse-dot shrink-0" />
              {!sidebarCollapsed && (
                <span className="text-xs text-accent-primary font-medium">Agents Active</span>
              )}
            </div>
            {!sidebarCollapsed && pendingActions.length > 0 && (
              <button
                onClick={() => setApprovalOpen(true)}
                className="mt-2 w-full text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2 py-1.5 hover:bg-amber-500/20 transition-colors"
              >
                {pendingActions.length} action{pendingActions.length > 1 ? 's' : ''} pending
              </button>
            )}
          </div>
        </nav>

        {/* Bottom nav */}
        <div className="px-3 py-3 border-t border-border space-y-1">
          {bottomNavItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `nav-item ${isActive ? 'active' : ''} ${sidebarCollapsed ? 'justify-center' : ''}`
              }
              title={sidebarCollapsed ? item.label : undefined}
            >
              <item.icon className="w-5 h-5 shrink-0" />
              {!sidebarCollapsed && <span>{item.label}</span>}
            </NavLink>
          ))}

          {/* User */}
          <div className={`flex items-center gap-3 px-3 py-2 mt-2 ${sidebarCollapsed ? 'justify-center' : ''}`}>
            {user?.picture ? (
              <img src={user.picture} alt={user.name} className="w-8 h-8 rounded-full shrink-0 ring-2 ring-accent-primary/30" />
            ) : (
              <div className="w-8 h-8 rounded-full bg-accent-primary/20 flex items-center justify-center shrink-0">
                <span className="text-xs font-bold text-accent-primary">{user?.name?.[0] || 'U'}</span>
              </div>
            )}
            {!sidebarCollapsed && (
              <div className="flex-1 min-w-0">
                <p className="text-xs font-semibold text-text-primary truncate">{user?.name}</p>
                <p className="text-xs text-text-muted truncate">{user?.email}</p>
              </div>
            )}
            {!sidebarCollapsed && (
              <button onClick={handleLogout} className="text-text-muted hover:text-accent-rose transition-colors" title="Logout">
                <LogOut className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>

        {/* Collapse button */}
        <button
          onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
          className="absolute -right-3 top-20 w-6 h-6 rounded-full bg-background-elevated border border-border flex items-center justify-center text-text-muted hover:text-text-primary hover:border-accent-primary transition-all z-10"
        >
          {sidebarCollapsed ? <ChevronRight className="w-3 h-3" /> : <ChevronLeft className="w-3 h-3" />}
        </button>
      </motion.aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top Header */}
        <header className="flex items-center justify-between px-6 py-4 border-b border-border bg-background-secondary/50 backdrop-blur-sm">
          <div>
            <h1 className="text-lg font-semibold text-text-primary">AI Executive Assistant</h1>
            <p className="text-xs text-text-muted">
              {new Date().toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
            </p>
          </div>
          <div className="flex items-center gap-3">
            {/* Agent Run Button */}
            <button
              onClick={() => {}}
              className="flex items-center gap-2 px-3 py-2 rounded-xl bg-accent-primary/10 border border-accent-primary/20 text-accent-primary text-xs font-medium hover:bg-accent-primary/20 transition-colors"
            >
              <Zap className="w-4 h-4" />
              Run Agents
            </button>

            {/* Notifications */}
            <button
              onClick={() => setNotificationPanelOpen(!notificationPanelOpen)}
              className="relative p-2.5 rounded-xl bg-background-elevated border border-border hover:border-accent-primary/50 transition-colors"
            >
              <Bell className="w-5 h-5 text-text-secondary" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-5 h-5 rounded-full bg-accent-rose text-white text-xs flex items-center justify-center font-bold">
                  {unreadCount > 9 ? '9+' : unreadCount}
                </span>
              )}
            </button>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 overflow-y-auto p-6">
          <motion.div
            key={window.location.pathname}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25 }}
          >
            {children}
          </motion.div>
        </main>
      </div>

      {/* Notification Panel */}
      <NotificationPanel isOpen={notificationPanelOpen} onClose={() => setNotificationPanelOpen(false)} />

      {/* Agent Approval Modal */}
      <AgentApprovalModal isOpen={approvalOpen} onClose={() => setApprovalOpen(false)} />
    </div>
  );
}
