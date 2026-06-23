import { motion, AnimatePresence } from 'framer-motion';
import { X, Bell, CheckCheck } from 'lucide-react';
import { useNotificationStore } from '../stores';
import { formatDistanceToNow } from 'date-fns';
import clsx from 'clsx';

interface Props {
  isOpen: boolean;
  onClose: () => void;
}

const typeIcons: Record<string, string> = {
  email_alert: '🚨',
  meeting_reminder: '📅',
  task_due: '⏰',
  agent_action: '🤖',
  daily_briefing: '☀️',
  weekly_report: '📊',
  system: '⚙️',
  reminder: '⏰',
};

export function NotificationPanel({ isOpen, onClose }: Props) {
  const { notifications, markRead, markAllRead, unreadCount } = useNotificationStore();

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-40"
            onClick={onClose}
          />

          {/* Panel */}
          <motion.aside
            initial={{ x: '100%', opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: '100%', opacity: 0 }}
            transition={{ type: 'spring', damping: 25, stiffness: 200 }}
            className="fixed right-0 top-0 h-full w-96 z-50 flex flex-col glass-card rounded-none rounded-l-2xl shadow-card-hover border-r-0"
          >
            {/* Header */}
            <div className="flex items-center justify-between p-5 border-b border-border">
              <div className="flex items-center gap-2">
                <Bell className="w-5 h-5 text-accent-primary" />
                <h2 className="font-semibold text-text-primary">Notifications</h2>
                {unreadCount > 0 && (
                  <span className="px-2 py-0.5 rounded-full bg-accent-rose text-white text-xs font-bold">
                    {unreadCount}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                {unreadCount > 0 && (
                  <button
                    onClick={markAllRead}
                    className="flex items-center gap-1 text-xs text-text-muted hover:text-accent-primary transition-colors"
                  >
                    <CheckCheck className="w-3.5 h-3.5" />
                    All read
                  </button>
                )}
                <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-background-elevated transition-colors">
                  <X className="w-4 h-4 text-text-muted" />
                </button>
              </div>
            </div>

            {/* Notifications list */}
            <div className="flex-1 overflow-y-auto p-3 space-y-2">
              {notifications.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-text-muted">
                  <Bell className="w-12 h-12 mb-3 opacity-30" />
                  <p className="text-sm">No notifications yet</p>
                  <p className="text-xs mt-1">Agent updates will appear here</p>
                </div>
              ) : (
                notifications.map((notification) => (
                  <motion.div
                    key={notification.id}
                    initial={{ opacity: 0, x: 20 }}
                    animate={{ opacity: 1, x: 0 }}
                    className={clsx(
                      'p-4 rounded-xl border transition-all duration-200 cursor-pointer',
                      notification.is_read
                        ? 'border-border bg-background-elevated/30'
                        : 'border-accent-primary/30 bg-accent-primary/5',
                      notification.priority === 'critical' && !notification.is_read && 'border-red-500/30 bg-red-500/5 glow-red'
                    )}
                    onClick={() => !notification.is_read && markRead(notification.id)}
                  >
                    <div className="flex items-start gap-3">
                      <span className="text-lg shrink-0 mt-0.5">
                        {typeIcons[notification.type] || '🔔'}
                      </span>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <p className="text-sm font-medium text-text-primary leading-tight">
                            {notification.title}
                          </p>
                          {!notification.is_read && (
                            <div className="w-1.5 h-1.5 rounded-full bg-accent-primary shrink-0" />
                          )}
                        </div>
                        <p className="text-xs text-text-muted mt-1 leading-relaxed">
                          {notification.message}
                        </p>
                        <p className="text-xs text-text-muted/60 mt-1.5">
                          {formatDistanceToNow(new Date(notification.created_at), { addSuffix: true })}
                        </p>
                      </div>
                    </div>
                  </motion.div>
                ))
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
