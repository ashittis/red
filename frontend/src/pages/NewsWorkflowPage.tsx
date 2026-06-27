import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Newspaper, ExternalLink, Sparkles, Loader2, Database } from "lucide-react";
import type { IssueSummary, IssueDetail, LeaderRosterItem, CopilotResult } from "../types";
import { useApi } from "../hooks/useApi";
import { api, ApiError } from "../api/client";
import { useCopilot } from "../copilot/context";
import { Card } from "../components/ui/card";
import { Skeleton } from "../components/ui/skeleton";
import { topicLabel, shortDate } from "../lib/format";

// Projection editor — captures HOW to respond (who/tone/framing/humor, R-NW-3), then
// generates a draft that inherits it. Editing + regenerating is just upsert + draft again.
function ProjectionPanel({ issue, onGenerated }: { issue: IssueDetail; onGenerated: () => void }) {
  const { data: leaders } = useApi<LeaderRosterItem[]>("/api/leaders");
  const [leaderId, setLeaderId] = useState("");
  const [stance, setStance] = useState("");
  const [tone, setTone] = useState("");
  const [framing, setFraming] = useState("");
  const [humor, setHumor] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (leaders && leaders.length > 0 && !leaderId) setLeaderId(leaders[0].id);
  }, [leaders, leaderId]);

  // Prefill from an existing projection for this (issue, leader) pairing.
  useEffect(() => {
    const p = issue.projections.find((x) => x.leader_id === leaderId);
    setStance(p?.stance ?? "");
    setTone(p?.tone ?? "");
    setFraming(p?.framing ?? "");
    setHumor(p?.humor_level ?? 0);
  }, [issue, leaderId]);

  const generate = async () => {
    if (!leaderId) return;
    setBusy(true);
    setErr(null);
    try {
      const proj = await api.post<{ id: string }>("/api/projections", {
        issue_id: issue.id, leader_id: leaderId, stance, tone, framing, humor_level: humor,
      });
      const res = await api.post<CopilotResult>(`/api/projections/${proj.id}/draft`, {});
      if (res.version) {
        window.dispatchEvent(new Event("red-draft-changed"));
        onGenerated();
      }
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "generation failed");
    } finally {
      setBusy(false);
    }
  };

  const field = "w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-[13px] outline-none focus:border-primary";
  const labelCls = "mb-1 block text-[11px] font-medium uppercase tracking-wide text-muted-foreground";

  return (
    <div className="space-y-3">
      <h3 className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        Projection — how do we respond?
      </h3>
      <div className="grid grid-cols-2 gap-3">
        <label>
          <span className={labelCls}>Who responds</span>
          <select value={leaderId} onChange={(e) => setLeaderId(e.target.value)} className={field}>
            {(leaders ?? []).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </label>
        <label>
          <span className={labelCls}>Tone</span>
          <input value={tone} onChange={(e) => setTone(e.target.value)} placeholder="defiant / measured" className={field} />
        </label>
      </div>
      <label className="block">
        <span className={labelCls}>Stance</span>
        <input value={stance} onChange={(e) => setStance(e.target.value)} placeholder="what position to take" className={field} />
      </label>
      <label className="block">
        <span className={labelCls}>Framing</span>
        <input value={framing} onChange={(e) => setFraming(e.target.value)} placeholder="the angle to lead with" className={field} />
      </label>
      <label className="block">
        <span className={labelCls}>Humor — {humor.toFixed(1)}</span>
        <input type="range" min={0} max={1} step={0.1} value={humor}
          onChange={(e) => setHumor(parseFloat(e.target.value))} className="w-full accent-primary" />
      </label>
      <button
        disabled={busy || !leaderId}
        onClick={generate}
        className="inline-flex items-center justify-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-[13px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
      >
        {busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
        {issue.projections.some((p) => p.leader_id === leaderId) ? "Regenerate draft" : "Generate draft"}
      </button>
      {err && <p className="text-[12px] text-danger">{err}</p>}
    </div>
  );
}

export default function NewsWorkflowPage() {
  const { data: issues, loading, error, reload } = useApi<IssueSummary[]>("/api/issues");
  const [selected, setSelected] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);
  const { setContext } = useCopilot();
  const navigate = useNavigate();

  useEffect(() => {
    if (issues && issues.length > 0 && !selected) setSelected(issues[0].id);
  }, [issues, selected]);

  const { data: issue } = useApi<IssueDetail>(selected ? `/api/issues/${selected}` : null, [selected]);

  useEffect(() => {
    setContext({ screen: "news", issue_id: selected ?? null });
    return () => setContext({ screen: "news" });
  }, [selected, setContext]);

  const seed = async () => {
    setSeeding(true);
    try {
      await api.post("/api/issues/seed", {});
      reload();
    } finally {
      setSeeding(false);
    }
  };

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1>News & Issues</h1>
          <p className="text-[13px] text-muted-foreground">
            Developments grouped by issue. Capture how to respond as a projection, then
            generate a draft that inherits it.
          </p>
        </div>
        <button
          onClick={seed}
          disabled={seeding}
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-card px-3 py-1.5 text-[12px] text-foreground hover:border-primary hover:text-primary disabled:opacity-50"
        >
          {seeding ? <Loader2 size={13} className="animate-spin" /> : <Database size={13} />} Seed from L1/L2
        </button>
      </div>

      {loading && <Skeleton className="h-40 w-full rounded-lg" />}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {issues && issues.length === 0 && (
        <Card className="p-8 text-center text-[13px] text-muted-foreground">
          No issues yet. Click <strong>Seed from L1/L2</strong> to build them from ingested
          news and narrative briefs.
        </Card>
      )}

      {issues && issues.length > 0 && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[300px_1fr]">
          <ul className="overflow-hidden rounded-lg border border-border bg-card">
            {issues.map((i) => (
              <li key={i.id}>
                <button
                  onClick={() => setSelected(i.id)}
                  className={`flex w-full items-center justify-between gap-2 border-b border-border px-3 py-2.5 text-left last:border-0 transition-colors ${
                    selected === i.id ? "bg-primary/5" : "hover:bg-secondary/40"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="truncate text-[13px] font-medium text-foreground">{topicLabel(i.title)}</div>
                    <div className="text-[11px] text-muted-foreground">{i.development_count} developments</div>
                  </div>
                  {i.projection_count > 0 && (
                    <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                      {i.projection_count} proj
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>

          <div className="space-y-5">
            <Card className="p-5">
              {issue ? <ProjectionPanel issue={issue} onGenerated={() => navigate("/drafts")} /> : <Skeleton className="h-48 w-full" />}
            </Card>

            <div>
              <h3 className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                <Newspaper size={13} /> Developments
              </h3>
              {issue && issue.developments.length === 0 && (
                <Card className="p-4 text-center text-[13px] text-muted-foreground">No developments tagged to this issue yet.</Card>
              )}
              <ul className="space-y-2">
                {issue?.developments.map((d) => (
                  <li key={d.id} className="rounded-lg border border-border bg-card px-3 py-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-[13px] font-medium text-foreground">{d.title}</div>
                        <div className="text-[11px] text-muted-foreground">
                          {d.publisher} · {shortDate(d.published_at)}
                        </div>
                        {d.body && <p className="mt-1 text-[12px] italic text-muted-foreground">{d.body}</p>}
                      </div>
                      {d.source_url && (
                        <a href={d.source_url} target="_blank" rel="noreferrer" className="shrink-0 text-muted-foreground hover:text-primary">
                          <ExternalLink size={14} />
                        </a>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
