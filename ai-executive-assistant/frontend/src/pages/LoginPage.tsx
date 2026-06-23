import { useEffect } from 'react';
import { motion } from 'framer-motion';
import { Bot, Zap, Shield, Brain, Sparkles } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { authApi } from '../api/client';
import toast from 'react-hot-toast';
import axios from 'axios';

const features = [
  { icon: Brain, label: 'AI Email Intelligence', desc: 'Summarize, classify & prioritize your inbox automatically' },
  { icon: Zap, label: 'Autonomous Agents', desc: '10 specialized agents working 24/7 on your behalf' },
  { icon: Shield, label: 'Smart Scheduling', desc: 'Auto-detect meeting requests and book your calendar' },
  { icon: Sparkles, label: 'Daily Briefings', desc: 'Wake up to AI-curated summaries of what matters most' },
];

export function LoginPage() {
  const [params] = useSearchParams();

  useEffect(() => {
    // Show error if redirected back from failed OAuth callback
    const error = params.get('error');
    if (error === 'auth_failed') {
      toast.error('Sign-in failed. Please try again — make sure popups are not blocked and both servers are running.');
    }
  }, []);

  const handleGoogleLogin = async () => {
    try {
      const data = await authApi.getGoogleLoginUrl();
      window.location.href = data.auth_url;
    } catch (err) {
      if (axios.isAxiosError(err)) {
        if (!err.response) {
          toast.error(
            'Cannot reach the backend API at localhost:8000. Start it with: make dev-backend',
          );
          return;
        }
        if (err.response.status === 503) {
          toast.error(
            'Google OAuth is not configured yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env',
          );
          return;
        }
      }
      toast.error('Login failed. Check the backend logs for details.');
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 relative overflow-hidden">
      {/* Animated background */}
      <div className="absolute inset-0 overflow-hidden">
        <div className="absolute -top-40 -right-40 w-96 h-96 bg-accent-primary/20 rounded-full blur-3xl animate-pulse" />
        <div className="absolute -bottom-40 -left-40 w-96 h-96 bg-accent-secondary/20 rounded-full blur-3xl animate-pulse" style={{ animationDelay: '1s' }} />
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-accent-cyan/5 rounded-full blur-3xl" />
      </div>

      <div className="relative z-10 w-full max-w-5xl mx-auto grid lg:grid-cols-2 gap-12 items-center">
        {/* Left: Hero */}
        <motion.div
          initial={{ opacity: 0, x: -30 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.6 }}
        >
          <div className="flex items-center gap-3 mb-8">
            <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-accent-primary to-accent-secondary flex items-center justify-center shadow-glow-lg">
              <Bot className="w-7 h-7 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold gradient-text">AI Executive</h1>
              <p className="text-sm text-text-muted">Assistant Platform</p>
            </div>
          </div>

          <h2 className="text-4xl lg:text-5xl font-bold text-text-primary leading-tight mb-4">
            Your Personal{' '}
            <span className="gradient-text">AI Secretary</span>
          </h2>
          <p className="text-lg text-text-secondary mb-8 leading-relaxed">
            10 specialized AI agents autonomously manage your emails, calendar, contacts, and meetings — so you can focus on what matters.
          </p>

          {/* Features */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {features.map((f, i) => (
              <motion.div
                key={f.label}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.1 * i + 0.3 }}
                className="flex items-start gap-3 p-4 rounded-xl bg-background-card/60 border border-border"
              >
                <div className="w-8 h-8 rounded-lg bg-accent-primary/20 flex items-center justify-center shrink-0 mt-0.5">
                  <f.icon className="w-4 h-4 text-accent-primary" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-text-primary">{f.label}</p>
                  <p className="text-xs text-text-muted mt-0.5 leading-relaxed">{f.desc}</p>
                </div>
              </motion.div>
            ))}
          </div>
        </motion.div>

        {/* Right: Login Card */}
        <motion.div
          initial={{ opacity: 0, x: 30, scale: 0.95 }}
          animate={{ opacity: 1, x: 0, scale: 1 }}
          transition={{ duration: 0.6, delay: 0.2 }}
        >
          <div className="glass-card p-8">
            <div className="text-center mb-8">
              <h3 className="text-2xl font-bold text-text-primary mb-2">Welcome Back</h3>
              <p className="text-text-muted text-sm">Sign in with your Google account to continue</p>
            </div>

            {/* Google Login Button */}
            <button
              id="google-login-btn"
              onClick={handleGoogleLogin}
              className="w-full flex items-center justify-center gap-3 py-4 rounded-xl bg-white text-gray-800 font-semibold text-sm hover:bg-gray-50 transition-all duration-300 shadow-lg hover:shadow-xl mb-6"
            >
              <svg width="20" height="20" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
              </svg>
              Continue with Google
            </button>

            {/* Divider */}
            <div className="flex items-center gap-3 mb-6">
              <div className="flex-1 h-px bg-border" />
              <span className="text-xs text-text-muted">Secure OAuth 2.0</span>
              <div className="flex-1 h-px bg-border" />
            </div>

            {/* Permissions info */}
            <div className="space-y-2 mb-6">
              <p className="text-xs text-text-muted font-medium mb-3">Permissions requested:</p>
              {['Read & manage Gmail', 'Google Calendar access', 'Google Contacts', 'Google Drive (read-only)'].map((p) => (
                <div key={p} className="flex items-center gap-2">
                  <div className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                  <span className="text-xs text-text-secondary">{p}</span>
                </div>
              ))}
            </div>

            <p className="text-xs text-center text-text-muted">
              🔒 Your data is encrypted and never shared with third parties
            </p>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
