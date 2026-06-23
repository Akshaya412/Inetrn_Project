import { motion, AnimatePresence } from 'framer-motion';
import { X, CheckCircle, XCircle, Bot, AlertTriangle } from 'lucide-react';
import { useAgentStore } from '../stores';
import { agentsApi } from '../api/client';
import { useState } from 'react';
import toast from 'react-hot-toast';

interface Props {
  isOpen: boolean;
  onClose: () => void;
}

export function AgentApprovalModal({ isOpen, onClose }: Props) {
  const { pendingActions, removeAction } = useAgentStore();
  const [processing, setProcessing] = useState<string | null>(null);

  const handleDecision = async (actionId: string, approved: boolean) => {
    setProcessing(actionId);
    try {
      await agentsApi.approveAction(actionId, approved);
      removeAction(actionId);
      toast.success(approved ? '✅ Action approved and executed' : '❌ Action rejected');
      if (pendingActions.length === 1) onClose();
    } catch (error) {
      toast.error('Failed to process action');
    } finally {
      setProcessing(null);
    }
  };

  return (
    <AnimatePresence>
      {isOpen && pendingActions.length > 0 && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            onClick={onClose}
          />

          {/* Modal */}
          <motion.div
            initial={{ scale: 0.9, opacity: 0, y: 20 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={{ scale: 0.9, opacity: 0, y: 20 }}
            transition={{ type: 'spring', damping: 25 }}
            className="relative glass-card w-full max-w-lg p-6 z-10"
          >
            {/* Header */}
            <div className="flex items-start justify-between mb-6">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-amber-500/20 border border-amber-500/30 flex items-center justify-center">
                  <Bot className="w-5 h-5 text-amber-400" />
                </div>
                <div>
                  <h2 className="text-lg font-semibold text-text-primary">Agent Action Required</h2>
                  <p className="text-sm text-text-muted">
                    {pendingActions.length} action{pendingActions.length > 1 ? 's' : ''} pending your approval
                  </p>
                </div>
              </div>
              <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-background-elevated transition-colors">
                <X className="w-4 h-4 text-text-muted" />
              </button>
            </div>

            {/* Actions list */}
            <div className="space-y-3 max-h-96 overflow-y-auto">
              {pendingActions.map((action) => (
                <div
                  key={action.id}
                  className="p-4 rounded-xl bg-background-elevated border border-border"
                >
                  <div className="flex items-center gap-2 mb-2">
                    <span className="agent-badge pending text-xs">{action.agent_name}</span>
                  </div>
                  <p className="text-sm font-medium text-text-primary mb-1">{action.action}</p>
                  {Object.keys(action.input_data).length > 0 && (
                    <div className="mt-2 p-3 rounded-lg bg-background text-xs text-text-muted font-mono overflow-x-auto">
                      {JSON.stringify(action.input_data, null, 2)}
                    </div>
                  )}

                  {/* Warning */}
                  <div className="flex items-start gap-2 mt-3 p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20">
                    <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                    <p className="text-xs text-amber-300">
                      This action will be executed on your behalf. Review carefully before approving.
                    </p>
                  </div>

                  {/* Buttons */}
                  <div className="flex gap-2 mt-4">
                    <button
                      onClick={() => handleDecision(action.id, true)}
                      disabled={processing === action.id}
                      className="flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl bg-emerald-500/20 border border-emerald-500/30 text-emerald-400 text-sm font-medium hover:bg-emerald-500/30 transition-all disabled:opacity-50"
                    >
                      <CheckCircle className="w-4 h-4" />
                      Approve
                    </button>
                    <button
                      onClick={() => handleDecision(action.id, false)}
                      disabled={processing === action.id}
                      className="flex-1 flex items-center justify-center gap-2 py-2.5 rounded-xl bg-red-500/20 border border-red-500/30 text-red-400 text-sm font-medium hover:bg-red-500/30 transition-all disabled:opacity-50"
                    >
                      <XCircle className="w-4 h-4" />
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
