import type { Brief } from "../types";
import { cn } from "./ui/utils";
import { Badge } from "./ui/badge";
import { firstSentence, realOpposition, sourceInitials, topicLabel, windowLabel } from "../lib/format";

// One brief as a board card — Ledger kpi-surface card styling.
export default function BriefCard({ brief, onClick }: { brief: Brief; onClick: () => void }) {
  const opposition = realOpposition(brief.opposition_beneficiary);
  const win = windowLabel(brief.window_start, brief.window_end);
  const sources = brief.source_names ?? [];
  const conf = Math.round((brief.ideology?.confidence ?? 0) * 100);
  const ok = brief.status === "validated";

  return (
    <button
      onClick={onClick}
      className="kpi-surface relative w-full text-left rounded-lg border border-border hover:border-border-strong shadow-[0_1px_2px_rgba(19,24,27,0.05)] hover:shadow-[0_2px_12px_rgba(19,24,27,0.10)] transition-all cursor-pointer group p-4 flex flex-col gap-3 overflow-hidden"
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge variant="outline" className="text-primary border-primary/30">
          {topicLabel(brief.primary_topic)}
        </Badge>
        {opposition.map((o) => (
          <Badge key={o} className="bg-warning/15 text-warning border-transparent">
            {o} risk
          </Badge>
        ))}
        {brief.salience === "high" && <Badge variant="secondary">high salience</Badge>}
      </div>

      <p className="text-[13px] font-medium leading-snug text-foreground line-clamp-2">
        {firstSentence(brief.significance, 160)}
      </p>

      <div>
        <div className="flex items-center justify-between mb-1 text-[11px] text-muted-foreground">
          <span>Ideology confidence</span>
          <span className="font-mono tabular-nums font-medium text-foreground">{conf}%</span>
        </div>
        <div className="h-1.5 rounded-full bg-muted overflow-hidden">
          <div className={cn("h-full rounded-full", ok ? "bg-success" : "bg-warning")} style={{ width: `${conf}%` }} />
        </div>
      </div>

      <div className="flex items-center justify-between pt-1">
        <div className="flex -space-x-1.5">
          {sources.slice(0, 3).map((s, i) => (
            <span
              key={i}
              className="flex h-6 w-6 items-center justify-center rounded-full border border-card bg-muted-foreground text-[9px] font-bold text-white"
              title={s}
            >
              {sourceInitials(s)}
            </span>
          ))}
          {sources.length > 3 && (
            <span className="flex h-6 w-6 items-center justify-center rounded-full border border-card bg-secondary text-[9px] font-bold text-muted-foreground">
              +{sources.length - 3}
            </span>
          )}
        </div>
        <span className="text-[11px] text-muted-foreground">
          {brief.n_articles} article{brief.n_articles === 1 ? "" : "s"}
          {win ? ` · ${win}` : ""}
        </span>
      </div>
    </button>
  );
}
