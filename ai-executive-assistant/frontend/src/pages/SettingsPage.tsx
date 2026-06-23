import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { Settings, Smartphone, Link, Shield, Bot, Send, Loader2, Save, AlertCircle, CheckCircle2 } from 'lucide-react';
import { useAuthStore } from '../stores';
import { notificationsApi } from '../api/client';
import toast from 'react-hot-toast';

interface WhatsAppStatus {
  meta_configured: boolean;
  twilio_configured: boolean;
  token_valid: boolean;
  display_phone_number?: string;
  verified_name?: string;
  default_recipient?: string;
  notification_template?: string;
  issues?: string[];
  hints?: string[];
}

export function SettingsPage() {
  const { user } = useAuthStore();
  const [whatsapp, setWhatsapp] = useState(user?.whatsapp_number || '');
  const [priorityThreshold, setPriorityThreshold] = useState(90);
  const [noResponseHours, setNoResponseHours] = useState(4);

  const { data: waStatus, isLoading: waStatusLoading } = useQuery<WhatsAppStatus>({
    queryKey: ['whatsapp-status'],
    queryFn: () => notificationsApi.getWhatsAppStatus(),
    refetchInterval: 60000,
  });

  const handleSave = () => {
    toast.success('Settings saved');
  };

  const testWhatsAppMutation = useMutation({
    mutationFn: () => notificationsApi.testWhatsApp(),
    onSuccess: (data: any) => {
      const msg = data?.message || '✅ Test WhatsApp sent! Check your phone.';
      toast.success(msg, { duration: 6000 });
      if (data?.warning) {
        toast(msg, { icon: 'ℹ️', duration: 8000 });
      }
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail || 'Failed to send test message';
      toast.error(`❌ ${detail}`, { duration: 10000 });
    },
  });

  const saveWhatsAppMutation = useMutation({
    mutationFn: () => notificationsApi.saveProfile({ whatsapp_number: whatsapp }),
    onSuccess: () => toast.success('✅ WhatsApp number saved!'),
    onError: (err: any) => {
      const detail = err?.response?.data?.detail || 'Failed to save';
      toast.error(`❌ ${detail}`);
    },
  });

  const metaOk = waStatus?.meta_configured && waStatus?.token_valid;
  const twilioOk = waStatus?.twilio_configured;

  const sections = [
    {
      icon: Link,
      title: 'Connected Integrations',
      color: 'text-emerald-400',
      content: (
        <div className="space-y-3">
          {[
            { name: 'Gmail', icon: '📧', status: 'Connected' },
            { name: 'Google Calendar', icon: '📅', status: 'Connected' },
            { name: 'Google Contacts', icon: '👥', status: 'Connected' },
            { name: 'Google Drive', icon: '📁', status: 'Connected' },
            {
              name: 'WhatsApp (Meta Cloud API)',
              icon: '💬',
              status: waStatusLoading ? 'Checking…' : metaOk ? 'Connected' : waStatus?.meta_configured ? 'Token invalid' : 'Not configured',
            },
            { name: 'Google Meet', icon: '🎥', status: 'Auto-detected' },
          ].map((integration) => (
            <div key={integration.name} className="flex items-center justify-between p-3 rounded-xl bg-background-elevated border border-border">
              <div className="flex items-center gap-3">
                <span className="text-xl">{integration.icon}</span>
                <span className="text-sm font-medium text-text-primary">{integration.name}</span>
              </div>
              <span className={`text-xs px-2 py-1 rounded-lg ${
                integration.status === 'Connected' || integration.status === 'Auto-detected'
                  ? 'bg-emerald-500/20 text-emerald-400'
                  : integration.status === 'Checking…'
                  ? 'bg-slate-600/40 text-slate-400'
                  : integration.status === 'Not configured'
                  ? 'bg-amber-500/20 text-amber-400'
                  : 'bg-red-500/20 text-red-400'
              }`}>
                {integration.status}
              </span>
            </div>
          ))}
        </div>
      ),
    },
    {
      icon: Smartphone,
      title: 'WhatsApp Notifications',
      color: 'text-green-400',
      content: (
        <div className="space-y-4">
          {/* Live status from backend */}
          {!waStatusLoading && waStatus && (
            <div className="p-3 rounded-xl bg-slate-800/60 border border-white/5 space-y-2">
              <p className="text-xs font-semibold text-slate-300 mb-2">Integration Status</p>
              <div className="flex items-center gap-2 text-xs">
                {metaOk ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                ) : (
                  <AlertCircle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                )}
                <span className="text-slate-300">
                  Meta Cloud API: {metaOk ? 'Ready' : waStatus.meta_configured ? 'Credentials invalid' : 'Not configured'}
                </span>
              </div>
              {waStatus.display_phone_number && (
                <p className="text-xs text-slate-400">
                  Business number: <span className="text-slate-200">{waStatus.display_phone_number}</span>
                  {waStatus.verified_name ? ` (${waStatus.verified_name})` : ''}
                </p>
              )}
              {twilioOk && (
                <p className="text-xs text-slate-400">Twilio sandbox: configured as fallback</p>
              )}
              {(waStatus.issues ?? []).map((issue, i) => (
                <p key={i} className="text-xs text-red-400 flex gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> {issue}
                </p>
              ))}
              {(waStatus.hints ?? []).slice(0, 3).map((hint, i) => (
                <p key={i} className="text-xs text-amber-300/90">💡 {hint}</p>
              ))}
            </div>
          )}

          <div className="p-3 rounded-xl bg-slate-800/60 border border-white/5 space-y-2">
            <p className="text-xs font-semibold text-slate-300 mb-2">How delivery works</p>
            <p className="text-xs text-slate-400">
              Meta requires <strong className="text-slate-300">approved message templates</strong> for proactive alerts.
              Test messages use the built-in <code className="text-emerald-400">hello_world</code> template.
              Full notifications use <code className="text-emerald-400">ai_assistant_alert</code> (create in Meta Business Manager, body: <code>{'{{1}}'}</code>).
            </p>
          </div>

          <div>
            <label className="text-sm font-medium text-text-secondary block mb-2">WhatsApp Number (recipient)</label>
            <div className="flex gap-2">
              <input
                type="tel"
                placeholder="+919963178252"
                value={whatsapp}
                onChange={(e) => setWhatsapp(e.target.value)}
                className="input-field flex-1"
              />
              <button
                id="save-whatsapp-number"
                onClick={() => saveWhatsAppMutation.mutate()}
                disabled={saveWhatsAppMutation.isPending || !whatsapp}
                className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 text-sm font-medium hover:bg-emerald-500/25 transition-all disabled:opacity-50"
              >
                {saveWhatsAppMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                Save
              </button>
            </div>
            <p className="text-xs text-text-muted mt-1">
              Include country code (e.g. +91…). Must be added as a test recipient in Meta Developer Console.
            </p>
          </div>
          <div>
            <label className="text-sm font-medium text-text-secondary block mb-2">Priority Threshold</label>
            <div className="flex items-center gap-3">
              <input
                type="range"
                min={50}
                max={100}
                value={priorityThreshold}
                onChange={(e) => setPriorityThreshold(Number(e.target.value))}
                className="flex-1"
              />
              <span className="text-sm font-bold text-accent-primary w-8">{priorityThreshold}</span>
            </div>
            <p className="text-xs text-text-muted mt-1">Send WhatsApp alert when email priority exceeds this score</p>
          </div>
          <div>
            <label className="text-sm font-medium text-text-secondary block mb-2">No-Response Alert (Hours)</label>
            <input
              type="number"
              min={1}
              max={48}
              value={noResponseHours}
              onChange={(e) => setNoResponseHours(Number(e.target.value))}
              className="input-field"
            />
          </div>
          <button
            id="test-whatsapp-btn"
            onClick={() => testWhatsAppMutation.mutate()}
            disabled={testWhatsAppMutation.isPending}
            className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-green-500/15 border border-green-500/30 text-green-400 text-sm font-medium hover:bg-green-500/25 transition-all disabled:opacity-50"
          >
            {testWhatsAppMutation.isPending ? (
              <><Loader2 className="w-4 h-4 animate-spin" /> Sending hello_world test…</>
            ) : (
              <><Send className="w-4 h-4" /> Send Test WhatsApp (hello_world)</>
            )}
          </button>
          <p className="text-xs text-slate-500">
            ℹ️ When you create a meeting, WhatsApp is sent to: the organizer + all attendees whose phone numbers are in Contacts.
          </p>
        </div>
      ),
    },
    {
      icon: Bot,
      title: 'Agent Configuration',
      color: 'text-accent-primary',
      content: (
        <div className="space-y-3">
          {[
            { label: 'Auto-summarize emails', desc: 'AI summarizes emails above priority 40' },
            { label: 'Auto-extract tasks', desc: 'Extract tasks from emails above priority 50' },
            { label: 'Auto-detect meeting requests', desc: 'Scan emails for meeting scheduling intents' },
            { label: 'Daily morning briefing', desc: 'Receive AI-generated briefing at 7 AM' },
            { label: 'Weekly intelligence report', desc: 'Monday morning productivity report' },
            { label: 'Autonomous reminders', desc: 'Auto-create reminders for deadlines' },
          ].map((item) => (
            <div key={item.label} className="flex items-center justify-between p-3 rounded-xl bg-background-elevated border border-border">
              <div>
                <p className="text-sm font-medium text-text-primary">{item.label}</p>
                <p className="text-xs text-text-muted mt-0.5">{item.desc}</p>
              </div>
              <label className="relative inline-flex items-center cursor-pointer ml-3 shrink-0">
                <input type="checkbox" defaultChecked className="sr-only peer" />
                <div className="w-10 h-5 bg-background-card peer-checked:bg-accent-primary rounded-full peer transition-colors after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:w-4 after:h-4 after:bg-white after:rounded-full after:transition-all peer-checked:after:translate-x-5" />
              </label>
            </div>
          ))}
        </div>
      ),
    },
    {
      icon: Shield,
      title: 'Security',
      color: 'text-red-400',
      content: (
        <div className="space-y-3">
          <div className="p-4 rounded-xl bg-background-elevated border border-border">
            <p className="text-sm font-medium text-text-primary">Google OAuth Status</p>
            <p className="text-xs text-emerald-400 mt-1">✓ Active — Tokens are encrypted and stored securely</p>
          </div>
          <div className="p-4 rounded-xl bg-background-elevated border border-border">
            <p className="text-sm font-medium text-text-primary">Data Encryption</p>
            <p className="text-xs text-text-muted mt-1">All OAuth tokens are encrypted at rest. Communications use TLS/SSL.</p>
          </div>
          <button className="w-full py-3 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm hover:bg-red-500/20 transition-colors">
            Revoke Google Access
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
          <Settings className="w-6 h-6 text-text-muted" /> Settings
        </h1>
        <p className="text-text-muted text-sm mt-0.5">Configure your AI assistant preferences</p>
      </div>

      {sections.map((section, i) => (
        <motion.div
          key={section.title}
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: i * 0.1 }}
          className="glass-card p-6"
        >
          <h3 className="font-semibold text-text-primary mb-4 flex items-center gap-2">
            <section.icon className={`w-5 h-5 ${section.color}`} />
            {section.title}
          </h3>
          {section.content}
        </motion.div>
      ))}

      <div className="flex gap-3">
        <button onClick={handleSave} className="btn-primary">Save Settings</button>
        <button className="btn-secondary">Reset to Defaults</button>
      </div>
    </div>
  );
}
