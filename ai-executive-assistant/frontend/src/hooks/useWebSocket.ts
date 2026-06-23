import { useEffect, useRef, useCallback } from 'react';
import { useNotificationStore, useAgentStore } from '../stores';
import type { AgentAction } from '../types';

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000';

export function useWebSocket(userId: string | null) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const addNotification = useNotificationStore((s) => s.addNotification);
  const addPendingAction = useAgentStore((s) => s.addPendingAction);

  const connect = useCallback(() => {
    if (!userId) return;
    const ws = new WebSocket(`${WS_URL}/ws/${userId}`);
    wsRef.current = ws;

    ws.onopen = () => {
      console.log('WebSocket connected');
      const ping = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) ws.send('ping');
      }, 30000);
      ws.onclose = () => clearInterval(ping);
    };

    ws.onmessage = (event) => {
      try {
        const raw = event.data as string;
        // Backend sends plain-text "pong" as heartbeat — skip JSON parsing for it
        if (raw === 'pong' || raw === '"pong"') return;

        const msg = JSON.parse(raw);
        const { event: eventType, data } = msg as { event: string; data: Record<string, unknown> };

        if (eventType === 'approval_required') {
          addPendingAction(data as unknown as AgentAction);
          addNotification({
            id: Date.now().toString(),
            type: 'agent_action',
            title: '🤖 Agent Action Needs Approval',
            message: `${String(data.agent_name ?? data.agent)}: ${String(data.action ?? 'Action pending')}`,
            priority: 'high',
            is_read: false,
            created_at: new Date().toISOString(),
          });
        } else if (eventType === 'reminder') {
          addNotification({
            id: Date.now().toString(),
            type: 'reminder',
            title: String(data.title ?? 'Reminder'),
            message: String(data.message ?? ''),
            priority: 'normal',
            is_read: false,
            created_at: new Date().toISOString(),
          });
        } else if (eventType === 'daily_briefing') {
          addNotification({
            id: Date.now().toString(),
            type: 'daily_briefing',
            title: '☀️ Your Daily Briefing is Ready',
            message: 'Open dashboard to view your morning summary',
            priority: 'normal',
            is_read: false,
            created_at: new Date().toISOString(),
          });
        } else if (eventType === 'workflow_1_complete') {
          if (data.has_critical_emails) {
            const summary = data.summary as Record<string, number> | undefined;
            addNotification({
              id: Date.now().toString(),
              type: 'email_alert',
              title: '🚨 Critical Emails Detected',
              message: `${summary?.critical_emails ?? 0} critical email(s) require your attention`,
              priority: 'critical',
              is_read: false,
              created_at: new Date().toISOString(),
            });
          }
        } else if (eventType === 'meeting_created') {
          addNotification({
            id: Date.now().toString(),
            type: 'meeting_reminder',
            title: '📅 Meeting Scheduled',
            message: `"${String(data.title ?? 'Meeting')}" created. ${data.whatsapp_sent ? '📱 WhatsApp sent to attendees.' : ''}`,
            priority: 'normal',
            is_read: false,
            created_at: new Date().toISOString(),
          });
        }
      } catch (e) {
        // Only log genuine parse errors, not heartbeat noise
        if ((event.data as string) !== 'pong') {
          console.warn('WebSocket message parse error', e);
        }
      }
    };

    ws.onerror = () => console.error('WebSocket error');
    ws.onclose = () => {
      reconnectRef.current = setTimeout(connect, 3000);
    };
  }, [userId, addNotification, addPendingAction]);

  useEffect(() => {
    connect();
    return () => {
      clearTimeout(reconnectRef.current);
      wsRef.current?.close();
    };
  }, [connect]);

  return wsRef;
}
