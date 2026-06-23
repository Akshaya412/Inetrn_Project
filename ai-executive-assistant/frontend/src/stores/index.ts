import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { User, Notification, AgentAction } from '../types';

// ============================================================
// Auth Store
// ============================================================
interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  setTokens: (access: string, refresh: string) => void;
  setUser: (user: User) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
      setTokens: (access, refresh) => {
        localStorage.setItem('access_token', access);
        localStorage.setItem('refresh_token', refresh);
        set({ accessToken: access, refreshToken: refresh, isAuthenticated: true });
      },
      setUser: (user) => set({ user }),
      logout: () => {
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        set({ user: null, accessToken: null, refreshToken: null, isAuthenticated: false });
      },
    }),
    { name: 'auth-storage', partialize: (s) => ({ accessToken: s.accessToken, refreshToken: s.refreshToken, isAuthenticated: s.isAuthenticated }) }
  )
);

// ============================================================
// Notification Store
// ============================================================
interface NotificationState {
  notifications: Notification[];
  unreadCount: number;
  addNotification: (n: Notification) => void;
  markRead: (id: string) => void;
  markAllRead: () => void;
  setNotifications: (notifications: Notification[]) => void;
}

export const useNotificationStore = create<NotificationState>((set) => ({
  notifications: [],
  unreadCount: 0,
  setNotifications: (notifications) =>
    set({ notifications, unreadCount: notifications.filter((n) => !n.is_read).length }),
  addNotification: (notification) =>
    set((state) => ({
      notifications: [notification, ...state.notifications],
      unreadCount: notification.is_read ? state.unreadCount : state.unreadCount + 1,
    })),
  markRead: (id) =>
    set((state) => ({
      notifications: state.notifications.map((n) => (n.id === id ? { ...n, is_read: true } : n)),
      unreadCount: Math.max(0, state.unreadCount - 1),
    })),
  markAllRead: () =>
    set((state) => ({
      notifications: state.notifications.map((n) => ({ ...n, is_read: true })),
      unreadCount: 0,
    })),
}));

// ============================================================
// Agent Queue Store
// ============================================================
interface AgentQueueState {
  pendingActions: AgentAction[];
  isAgentRunning: boolean;
  setPendingActions: (actions: AgentAction[]) => void;
  addPendingAction: (action: AgentAction) => void;
  removeAction: (id: string) => void;
  setAgentRunning: (running: boolean) => void;
}

export const useAgentStore = create<AgentQueueState>((set) => ({
  pendingActions: [],
  isAgentRunning: false,
  setPendingActions: (pendingActions) => set({ pendingActions }),
  addPendingAction: (action) =>
    set((state) => ({ pendingActions: [action, ...state.pendingActions] })),
  removeAction: (id) =>
    set((state) => ({ pendingActions: state.pendingActions.filter((a) => a.id !== id) })),
  setAgentRunning: (isAgentRunning) => set({ isAgentRunning }),
}));

// ============================================================
// UI Store
// ============================================================
interface UIState {
  sidebarCollapsed: boolean;
  notificationPanelOpen: boolean;
  approvalModalOpen: boolean;
  setSidebarCollapsed: (v: boolean) => void;
  setNotificationPanelOpen: (v: boolean) => void;
  setApprovalModalOpen: (v: boolean) => void;
}

export const useUIStore = create<UIState>((set) => ({
  sidebarCollapsed: false,
  notificationPanelOpen: false,
  approvalModalOpen: false,
  setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
  setNotificationPanelOpen: (notificationPanelOpen) => set({ notificationPanelOpen }),
  setApprovalModalOpen: (approvalModalOpen) => set({ approvalModalOpen }),
}));
