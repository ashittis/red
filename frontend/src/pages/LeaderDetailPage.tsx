import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, ChevronLeft, ExternalLink, Newspaper } from "lucide-react";
import type { LeaderBrief, LeaderDetail, LeaderNewsItem } from "../types";
import { useApi } from "../hooks/useApi";
import StatusBadge from "../components/StatusBadge";
import StatCard from "../components/StatCard";
import { Badge } from "../components/ui/badge";
import { Card } from "../components/ui/card";
import { Skeleton } from "../components/ui/skeleton";
import { CheckCircle2, FileWarning } from "lucide-react";
import { shortDate, topicLabel } from "../lib/format";

// Stance → colour (matches the war-room's opportunity/neutral/risk vocab).
const STANCE_CLS: Record<string, string> = {
  opportunity: "bg-success/15 text-success",
  risk: "bg-danger/15 text-danger",
  neutral: "bg-secondary text-muted-foreground",
};

function LeaderNews({ leaderId, name }: { leaderId: string; name: string }) {
  // live-polling: news relevant to this leader, refreshed as the pipeline ingests.
  const { data, loading } = useApi<LeaderNewsItem[]>(`/api/leaders/${leaderId}/news`, [leaderId], { intervalMs: 30000 });
  return (
    <div>
      <h2 className="mb-3 flex items-center gap-2">
        <Newspaper size={16} className="text-primary" /> News about {name}
      </h2>
      {loading && <Skeleton className="h-32 w-full rounded-lg" />}
      {data && data.length === 0 && (
        <Card className="p-6 text-center text-[13px] text-muted-foreground">
          No relevant news yet. The feed updates automatically as ingestion runs.
        </Card>
      )}
      {data && data.length > 0 && (
        <ul className="space-y-2">
          {data.map((n) => (
            <li key={n.id} className="rounded-lg border border-border bg-card px-3.5 py-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[13px] font-medium text-foreground">{n.title}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted-foreground">
                    <span>{n.source_name}</span>
                    <span>· {shortDate(n.published_at)}</span>
                    <span className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${STANCE_CLS[n.dmk_stance] ?? STANCE_CLS.neutral}`}>
                      {n.dmk_stance}
                    </span>
                  </div>
                  {n.dmk_framing && <p className="mt-1 text-[12px] italic text-muted-foreground">{n.dmk_framing}</p>}
                  {n.why.length > 0 && (
                    <p className="mt-1 text-[10px] text-muted-foreground/70">why: {n.why.join(" · ")}</p>
                  )}
                </div>
                {n.url && (
                  <a href={n.url} target="_blank" rel="noreferrer" className="shrink-0 text-muted-foreground hover:text-primary">
                    <ExternalLink size={14} />
                  </a>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function initials(name: string): string {
  const parts = name.replace(/[^\p{L}\s.]/gu, "").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function SpeechPanel({ leaderId, leaderBriefId }: { leaderId: string; leaderBriefId: string }) {
  const { data: lb, loading } = useApi<LeaderBrief>(`/api/leaders/${leaderId}/briefs/${leaderBriefId}`, [leaderId, leaderBriefId]);
  if (loading) return <Skeleton className="h-40 w-full rounded-lg" />;
  if (!lb) return null;

  return (
    <div className="space-y-5">
      <div>
        <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Positioning</h3>
        <p className="text-[13px] leading-relaxed text-foreground">{lb.positioning}</p>
      </div>

      {/* SIGNATURE — Tamil speech */}
      <div>
        <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Draft speech (Tamil)</h3>
        <div className="rounded-xl border border-primary/20 bg-primary/5 p-5">
          <p className="whitespace-pre-line font-tamil text-xl font-medium leading-relaxed text-foreground">{lb.speech_ta || "—"}</p>
        </div>
        {lb.speech_en_gloss && <p className="mt-3 whitespace-pre-line text-[13px] italic leading-relaxed text-muted-foreground">{lb.speech_en_gloss}</p>}
      </div>

      {lb.talking_points.length > 0 && (
        <div>
          <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Talking points</h3>
          <ul className="space-y-2">
            {lb.talking_points.map((tp, i) => (
              <li key={i} className="rounded-lg border border-border bg-card px-3 py-2">
                <p className="font-tamil text-base text-foreground">{tp.ta}</p>
                {tp.en && <p className="mt-0.5 text-[11px] italic text-muted-foreground">{tp.en}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* what_not_to_say — distinct danger box */}
      {lb.what_not_to_say.length > 0 && (
        <div className="rounded-xl border-2 border-danger/40 bg-danger/10 p-4">
          <h3 className="mb-2 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-danger">
            <AlertTriangle size={14} strokeWidth={2} /> What NOT to say
          </h3>
          <ul className="list-inside list-disc space-y-1 text-[13px] text-foreground">
            {lb.what_not_to_say.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function LeaderDetailPage() {
  const { id = "" } = useParams();
  const { data: leader, loading, error } = useApi<LeaderDetail>(`/api/leaders/${id}`, [id]);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    if (leader && leader.recent_briefs.length > 0 && !selected) setSelected(leader.recent_briefs[0].leader_brief_id);
  }, [leader, selected]);

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <Link to="/leaders" className="inline-flex items-center gap-1 text-[12px] text-primary hover:underline">
        <ChevronLeft size={14} /> Back to roster
      </Link>

      {loading && <Skeleton className="h-24 w-full rounded-lg" />}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {leader && (
        <>
          <div className="flex items-start gap-5">
            <span className="w-20 h-20 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center shrink-0 text-2xl font-semibold text-primary">
              {initials(leader.name)}
            </span>
            <div className="flex-1 min-w-0">
              <h1>{leader.name}</h1>
              <p className="text-[13px] text-muted-foreground">{leader.role}</p>
              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted-foreground">
                {leader.constituency && <span>Constituency: {leader.constituency}</span>}
                {leader.assembly_segment && <span>· {leader.assembly_segment}</span>}
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {leader.policy_areas.map((p) => (
                  <Badge key={p} variant="outline" className="text-primary border-primary/30">
                    {p.replace(/_/g, " ")}
                  </Badge>
                ))}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <StatCard tone="success" icon={CheckCircle2} label="Validated" value={leader.validated_count} sub="all-time" />
            <StatCard tone="warning" icon={FileWarning} label="Flagged" value={leader.flagged_count} sub="all-time" />
          </div>

          <LeaderNews leaderId={id} name={leader.name} />

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-[320px_1fr]">
            {/* recent briefs list */}
            <div>
              <h2 className="mb-3">Recent leader briefs</h2>
              {leader.recent_briefs.length === 0 ? (
                <Card className="p-6 text-center text-[13px] text-muted-foreground">No briefs routed yet</Card>
              ) : (
                <ul className="overflow-hidden rounded-lg border border-border bg-card">
                  {leader.recent_briefs.map((b) => (
                    <li key={b.leader_brief_id}>
                      <button
                        onClick={() => setSelected(b.leader_brief_id)}
                        className={`flex w-full items-center justify-between gap-2 border-b border-border px-3 py-2.5 text-left last:border-0 transition-colors ${
                          selected === b.leader_brief_id ? "bg-primary/5" : "hover:bg-secondary/40"
                        }`}
                      >
                        <div>
                          <div className="text-[13px] font-medium text-foreground">{topicLabel(b.topic)}</div>
                          <div className="text-[11px] text-muted-foreground">{shortDate(b.date)}</div>
                        </div>
                        <StatusBadge status={b.status} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {/* speech */}
            <Card className="p-5">
              {selected ? (
                <SpeechPanel leaderId={id} leaderBriefId={selected} />
              ) : (
                <div className="text-center text-[13px] text-muted-foreground py-12">
                  This leader has no generated briefs yet. Route one from a validated narrative brief.
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
