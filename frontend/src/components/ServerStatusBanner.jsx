import React, { useEffect, useState } from 'react';
import { RefreshCw, WifiOff, AlertTriangle } from 'lucide-react';
import { subscribeServerStatus, wakeBackend } from '../services/api';

const ServerStatusBanner = ({ compact = false }) => {
  const [status, setStatus] = useState({ state: 'unknown', message: '' });
  const [retrying, setRetrying] = useState(false);

  useEffect(() => {
    return subscribeServerStatus(setStatus);
  }, []);

  if (status.state === 'ready' || status.state === 'unknown') {
    return null;
  }

  const handleRetry = async () => {
    setRetrying(true);
    await wakeBackend();
    setRetrying(false);
  };

  const isWaking = status.state === 'waking';
  const Icon = status.state === 'unconfigured' ? AlertTriangle : WifiOff;

  return (
    <div
      className={`rounded-xl border px-4 py-3 text-xs flex flex-wrap items-center justify-between gap-3 ${
        isWaking
          ? 'bg-neon-400/10 border-neon-400/30 text-neon-300'
          : 'bg-amber-500/10 border-amber-500/30 text-amber-400'
      } ${compact ? 'mb-4' : 'mb-6'}`}
    >
      <div className="flex items-center gap-2.5">
        {isWaking ? (
          <div className="w-3.5 h-3.5 border-2 border-neon-400/40 border-t-neon-400 rounded-full animate-spin shrink-0" />
        ) : (
          <Icon className="w-4 h-4 shrink-0" />
        )}
        <span>{status.message}</span>
      </div>
      {status.state !== 'unconfigured' && (
        <button
          type="button"
          onClick={handleRetry}
          disabled={retrying}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-900/80 border border-slate-700 hover:border-neon-400/40 text-white font-semibold transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`w-3 h-3 ${retrying ? 'animate-spin' : ''}`} />
          Retry
        </button>
      )}
    </div>
  );
};

export default ServerStatusBanner;
