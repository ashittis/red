import { Activity, Layers, MessageSquare, TrendingUp } from "lucide-react";
import type {
  DmkStance,
  EmergingNarrative,
  SentimentSnapshot,
  SocialNarratives,
  SocialSnapshots,
} from "../types";
import { useApi } from "../hooks/useApi";
import StatCard, { PageHeader, type Tone } from "../components/StatCard";
import { Badge } from "../components/ui/badge";
import { Card } from "../components/ui/card";
import { Skeleton } from "../components/ui/skeleton";

const SENTIMENT_META: { key: keyof SentimentSnapshot["sentiment_distribution"]; label: string; color: string }[] = [
  { key: "positive", label: "Positive", color: "var(--chart-3)" },
  { key: "neutral", label: "Neutral", color: "var(--chart-2)" },
  { key: "mixed", label: "Mixed", color: "var(--chart-4)" },
  { key: "negative", label: "Negative", color: "var(--chart-5)" },
];

const STANCE: Record<DmkStance, { tone: Tone; label: string }> = {
  opportunity: { tone: "success", label: "Opportunity" },
  neutral: { tone: "neutral", label: "Neutral" },
  risk: { tone: "danger", label: "Risk" },
};

function fmtWindow(start: string, end: string): string {
  const f = (s: string) => {
    const d = new Date(s);
    return Number.isNaN(d.getTime()) ? s : d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit" });
  };
  return `${f(start)} → ${f(end)}`;
}

function SentimentBar({ dist }: { dist: SentimentSnapshot["sentiment_distribution"] }) {
  const total = SENTIMENT_META.reduce((acc, m) => acc + (dist[m.key] ?? 0), 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-secondary">
        {SENTIMENT_META.map((m) => {
          const v = dist[m.key] ?? 0;
          if (!v) return null;
          return <div key={m.key} style={{ width: `${(v / total) * 100}%`, background: m.color }} title={`${m.label}: ${v}`} />;
        })}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
        {SENTIMENT_META.map((m) => (
          <span key={m.key} className="flex items-center gap-1 text-[11px] text-muted-foreground">
            <span className="inline-block h-2 w-2 rounded-full" style={{ background: m.color }} />
            {m.label} {dist[m.key] ?? 0}
          </span>
        ))}
      </div>
    </div>
  );
}

function SnapshotCard({ s }: { s: SentimentSnapshot }) {
  const stance = STANCE[s.dmk_stance] ?? STANCE.neutral;
  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-[14px] font-semibold text-foreground">{s.topic}</p>
          <p className="mt-0.5 text-[11px] text-muted-foreground">{fmtWindow(s.window_start, s.window_end)}</p>
        </div>
        <Badge variant="dot" className={stanceClass(stance.tone)}>{stance.label}</Badge>
      </div>

      <SentimentBar dist={s.sentiment_distribution} />

      {s.dominant_themes.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {s.dominant_themes.map((t, i) => (
            <Badge key={i} variant="secondary" className="font-normal">{t}</Badge>
          ))}
        </div>
      )}

      <p className="mt-auto text-[11px] text-muted-foreground">
        {s.n_posts} post{s.n_posts === 1 ? "" : "s"}
        {s.classification_model ? ` · ${s.classification_model}` : ""}
      </p>
    </Card>
  );
}

function stanceClass(tone: Tone): string {
  if (tone === "success") return "text-success before:bg-success bg-success/10";
  if (tone === "danger") return "text-danger before:bg-danger bg-danger/10";
  return "";
}

function NarrativeRow({ n }: { n: EmergingNarrative }) {
  const uncovered = n.related_brief_id == null;
  return (
    <div className="flex items-start justify-between gap-3 border-b border-border/60 px-4 py-3 last:border-0">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span className="truncate text-[13px] font-medium text-foreground">{n.topic}</span>
          {uncovered ? (
            <Badge variant="dot" className="text-danger before:bg-danger bg-danger/10">Uncovered</Badge>
          ) : (
            <Badge variant="secondary">Briefed</Badge>
          )}
        </div>
        <p className="mt-0.5 line-clamp-2 text-[12px] text-muted-foreground">{n.description}</p>
      </div>
      <div className="shrink-0 text-right">
        <p className="font-mono text-[14px] font-semibold tabular-nums text-foreground">{n.volume_multiplier}×</p>
        <p className="text-[10px] uppercase tracking-wide text-muted-foreground">vs baseline</p>
      </div>
    </div>
  );
}

export default function SocialPulsePage() {
  const { data, loading, error } = useApi<SocialSnapshots>("/api/social/snapshots");
  const { data: narrData } = useApi<SocialNarratives>("/api/social/narratives");

  const notBuilt = data?.layer4_status === "not_built";
  const snapshots = data?.snapshots ?? [];
  const narratives = narrData?.narratives ?? [];
  const hasData = data?.layer4_status === "ready" && snapshots.length > 0;

  const totalPosts = snapshots.reduce((acc, s) => acc + s.n_posts, 0);
  const uncovered = narratives.filter((n) => n.related_brief_id == null).length;

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader title="Social Pulse" subtitle="Layer 4 — Tamil voter sentiment & emerging-narrative spikes." />

      {loading && <Skeleton className="h-40 w-full rounded-lg" />}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {/* Honest empty-state — no fabricated sentiment numbers. */}
      {data && !hasData && (
        <Card className="px-6 py-12 text-center">
          <p className="text-[16px] font-semibold text-foreground">{notBuilt ? "Layer 4 isn’t built yet" : "No snapshots yet"}</p>
          <div className="mx-auto mt-2 max-w-md text-[13px] text-muted-foreground">
            {notBuilt ? (
              <>
                The data-acquisition spine exists (YouTube / X / Reddit fetchers), but two-pass sentiment, spike detection,
                and the feedback path are deferred until the upstream layers are verified at real volume. This screen will
                show real sentiment once that ships — never placeholder numbers.
              </>
            ) : (
              <>
                Layer 4 is live but no sentiment snapshots have been generated yet. Add social-source credentials and run a
                social pass (<span className="font-mono text-[12px]">run_social.py --all</span>) to populate this view.
              </>
            )}
          </div>
        </Card>
      )}

      {hasData && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Topics tracked" value={snapshots.length} icon={Layers} tone="info" />
            <StatCard label="Posts analyzed" value={totalPosts} icon={MessageSquare} tone="neutral" />
            <StatCard label="Emerging spikes" value={narratives.length} icon={TrendingUp} tone={narratives.length ? "warning" : "neutral"} />
            <StatCard label="Uncovered spikes" value={uncovered} icon={Activity} tone={uncovered ? "danger" : "success"} sub="no Layer 2 brief yet" />
          </div>

          {narratives.length > 0 && (
            <Card className="overflow-hidden p-0">
              <div className="border-b border-border px-4 py-3">
                <p className="text-[13px] font-semibold text-foreground">Emerging narratives</p>
                <p className="text-[11px] text-muted-foreground">Topics spiking above their trailing baseline. “Uncovered” = no narrative brief yet — the actionable signal.</p>
              </div>
              {narratives.map((n) => <NarrativeRow key={n.id} n={n} />)}
            </Card>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {snapshots.map((s) => <SnapshotCard key={s.id} s={s} />)}
          </div>
        </>
      )}
    </div>
  );
}
