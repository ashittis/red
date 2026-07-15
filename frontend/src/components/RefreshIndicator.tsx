import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { api } from "../api/client";

interface RefreshStatus {
  enabled: boolean;
  interval_s: number;
  running: boolean;
  runs: number;
  last_finished: string | null;
  last_error: string | null;
}

function ago(iso: string | null): string {
  if (!iso) return "never";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.round(s)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  return `${Math.round(s / 3600)}h ago`;
}

// Global live-status pill (sits in the Topbar, so it's on every screen). Polls the
// scheduler status; click to trigger an immediate refresh.
export default function RefreshIndicator() {
  // poll status every 15s; while a cycle runs, poll faster so the UI feels live.
  const { data, reload } = useApi<RefreshStatus>("/api/refresh/status", [], { intervalMs: 15000 });
  const [triggering, setTriggering] = useState(false);

  const running = !!data?.running || triggering;
  const refreshNow = async () => {
    setTriggering(true);
    try {
      await api.post("/api/refresh/now", {});
      reload();
    } finally {
      setTriggering(false);
    }
  };

  let label = "auto-refresh off";
  if (data?.running || triggering) label = "refreshing…";
  else if (data?.last_error) label = "refresh error";
  else if (data?.last_finished) label = `updated ${ago(data.last_finished)}`;
  else if (data?.enabled) label = "auto-refresh on";

  const dot = running ? "bg-success animate-pulse" : data?.last_error ? "bg-danger"
    : data?.enabled ? "bg-success" : "bg-muted-foreground";

  return (
    <button
      type="button"
      onClick={refreshNow}
      disabled={running}
      title={data?.last_error ? `Last refresh error: ${data.last_error}` : "Refresh now"}
      className="hidden md:flex h-7 px-2 rounded-md border border-border bg-card items-center gap-1.5 text-[11px] text-muted-foreground hover:border-border-strong hover:text-foreground transition-colors disabled:opacity-70"
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      <span className="tabular-nums">{label}</span>
      <RefreshCw size={12} strokeWidth={1.5} className={running ? "animate-spin" : ""} />
    </button>
  );
}
