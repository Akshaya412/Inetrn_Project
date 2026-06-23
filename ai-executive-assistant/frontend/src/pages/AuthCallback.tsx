import { useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuthStore } from '../stores';
import { authApi } from '../api/client';
import { motion } from 'framer-motion';
import { Bot, AlertCircle } from 'lucide-react';

export function AuthCallback() {
  const [params] = useSearchParams();
  const { setTokens, setUser } = useAuthStore();
  const navigate = useNavigate();
  const hasRun = useRef(false); // Prevents double-execution in React StrictMode

  useEffect(() => {
    // Guard against StrictMode double-invocation
    if (hasRun.current) return;
    hasRun.current = true;

    const token = params.get('token');
    const refresh = params.get('refresh');
    const error = params.get('error');

    if (error || !token || !refresh) {
      console.error('Auth callback error:', error || 'Missing tokens');
      navigate('/login?error=auth_failed', { replace: true });
      return;
    }

    // Persist tokens first, then fetch user profile
    setTokens(token, refresh);
    authApi
      .getMe()
      .then((user) => {
        setUser(user);
        navigate('/', { replace: true });
      })
      .catch((err) => {
        console.error('Failed to fetch user after auth:', err);
        navigate('/login?error=auth_failed', { replace: true });
      });
  }, []); // Empty deps — only run once on mount

  return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: 'var(--background-primary, #0a0f1e)' }}>
      <motion.div
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        className="text-center"
      >
        <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-violet-600 to-cyan-500 flex items-center justify-center mx-auto mb-4 shadow-lg animate-pulse">
          <Bot className="w-8 h-8 text-white" />
        </div>
        <p className="text-white font-semibold text-lg">Authenticating...</p>
        <p className="text-gray-400 text-sm mt-1">Setting up your AI assistant</p>
        <div className="mt-4 flex items-center justify-center gap-2 text-gray-500 text-xs">
          <AlertCircle className="w-3 h-3" />
          <span>Verifying your Google account</span>
        </div>
      </motion.div>
    </div>
  );
}

