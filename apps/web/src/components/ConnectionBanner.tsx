import { CloudOff, RefreshCw, WifiOff } from 'lucide-react';
import { useApp } from '../context/AppContext';

export function ConnectionBanner() {
  const { isOnline, backendStatus, outboxCount, syncOutboxNow, checkBackend } = useApp();

  if (isOnline && backendStatus === 'connected' && outboxCount === 0) {
    return null;
  }

  if (!isOnline) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-800 px-4 py-2 text-xs text-[#F4F3E9]">
        <div className="flex items-center gap-2">
          <WifiOff className="h-4 w-4 text-[#E6FF58]" />
          <span>
            <strong>Offline Mode:</strong> Live weather, live traffic, and fresh routing are unavailable. Showing
            cached IndexedDB data where stored.
            {outboxCount > 0 ? ` (${outboxCount} report(s) queued to sync)` : ''}
          </span>
        </div>
      </div>
    );
  }

  if (backendStatus === 'unreachable') {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 bg-amber-900 px-4 py-2 text-xs text-amber-50">
        <div className="flex items-center gap-2">
          <CloudOff className="h-4 w-4 text-[#E6FF58]" />
          <span>
            <strong>Backend Waking or Unreachable:</strong> SafeRoute Intelligence API could not be reached. Live
            routing/weather/ML inference are paused; cached snapshots remain viewable.
          </span>
        </div>
        <button
          onClick={() => void checkBackend()}
          className="inline-flex items-center gap-1 rounded-md bg-amber-800 px-2.5 py-1 font-medium hover:bg-amber-700"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      </div>
    );
  }

  if (outboxCount > 0) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#102F36] border-b border-white/10 px-4 py-2 text-xs text-[#D8EFF0]">
        <span>
          <strong>{outboxCount} offline hazard report(s)</strong> queued locally in IndexedDB.
        </span>
        <button
          onClick={() => void syncOutboxNow()}
          className="inline-flex items-center gap-1 rounded-md bg-[#E6FF58] px-2.5 py-1 font-semibold text-[#102F36] hover:brightness-95"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Sync Now
        </button>
      </div>
    );
  }

  return null;
}
