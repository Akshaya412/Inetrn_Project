import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export const api = axios.create({
  baseURL: `${API_BASE}/api`,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30000,
});

// Attach JWT token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auto-refresh token on 401
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true;
      try {
        const refresh = localStorage.getItem('refresh_token');
        if (refresh) {
          const resp = await axios.post(`${API_BASE}/api/auth/refresh`, { refresh_token: refresh });
          const newToken = resp.data.access_token;
          localStorage.setItem('access_token', newToken);
          original.headers.Authorization = `Bearer ${newToken}`;
          return api(original);
        }
      } catch {
        localStorage.clear();
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

// ============================================================
// API Helpers
// ============================================================

export const authApi = {
  getGoogleLoginUrl: () => api.get('/auth/google/login').then(r => r.data),
  refreshToken: (refresh_token: string) => api.post('/auth/refresh', { refresh_token }).then(r => r.data),
  getMe: () => api.get('/auth/me').then(r => r.data),
};

export const emailsApi = {
  list: (params?: { category?: string; min_priority?: number; limit?: number }) =>
    api.get('/emails/', { params }).then(r => r.data),
  get: (id: string) => api.get(`/emails/${id}`).then(r => r.data),
  sync: () => api.post('/emails/sync', {}, { timeout: 120000 }).then(r => r.data),
  rescore: () => api.post('/emails/rescore', {}).then(r => r.data),
  reply: (id: string, reply_type: string, custom_body?: string) =>
    api.post(`/emails/${id}/reply`, { reply_type, custom_body }).then(r => r.data),
  star: (id: string) => api.patch(`/emails/${id}/star`).then(r => r.data),
};

export const calendarApi = {
  getEvents: (days_ahead?: number) =>
    api.get('/calendar/events', { params: { days_ahead } }).then(r => r.data),
  createEvent: (data: object) => api.post('/calendar/events', data).then(r => r.data),
  getFreeSlots: (duration_minutes?: number, days_ahead?: number) =>
    api.get('/calendar/free-slots', { params: { duration_minutes, days_ahead } }).then(r => r.data),
};

export const contactsApi = {
  list: (params?: { search?: string; is_vip?: boolean; is_dormant?: boolean }) =>
    api.get('/contacts/', { params }).then(r => r.data),
  get: (id: string) => api.get(`/contacts/${id}`).then(r => r.data),
  create: (data: { name: string; email: string; phone?: string; company?: string; position?: string; is_vip?: boolean }) =>
    api.post('/contacts/', data).then(r => r.data),
};

export const tasksApi = {
  list: (params?: { status?: string; priority?: string }) =>
    api.get('/tasks/', { params }).then(r => r.data),
  create: (data: object) => api.post('/tasks/', data).then(r => r.data),
  updateStatus: (id: string, status: string) =>
    api.patch(`/tasks/${id}/status`, null, { params: { status } }).then(r => r.data),
};

export const agentsApi = {
  runAgent: (agent_name: string) => api.post(`/agents/run/${agent_name}`).then(r => r.data),
  getPendingActions: () => api.get('/agents/actions').then(r => r.data),
  approveAction: (action_id: string, approved: boolean) =>
    api.post('/agents/approve', { action_id, approved }).then(r => r.data),
};

export const notificationsApi = {
  list: (unread_only?: boolean) =>
    api.get('/notifications/', { params: { unread_only } }).then(r => r.data),
  markRead: (id: string) => api.patch(`/notifications/${id}/read`).then(r => r.data),
  saveProfile: (data: { whatsapp_number: string }) =>
    api.put('/notifications/profile', data).then(r => r.data),
  getWhatsAppStatus: () => api.get('/notifications/whatsapp-status').then(r => r.data),
  testWhatsApp: () => api.post('/notifications/test-whatsapp').then(r => r.data),
};

export const analyticsApi = {
  getDashboard: () => api.get('/analytics/dashboard').then(r => r.data),
  getEmailTrends: (days?: number) =>
    api.get('/analytics/email-trends', { params: { days } }).then(r => r.data),
};

export const adminApi = {
  getUsers: () => api.get('/admin/users').then(r => r.data),
  getSystemHealth: () => api.get('/admin/system-health').then(r => r.data),
};
