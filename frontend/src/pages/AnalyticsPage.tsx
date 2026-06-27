import { CheckCircle2, Clock, FileText, ShieldCheck } from "lucide-react";
import type { Analytics } from "../types";
import { useApi } from "../hooks/useApi";
import StatCard from "../components/StatCard";
import { Card } from "../components/ui/card";
import { Skeleton } from "../components/ui/skeleton";

function pct(x: number | null): string {
  return x === null ? "—" : `${Math.round(x * 100)}%`;
}

export default function AnalyticsPage() {
  const { data, loading, error } = useApi<Analytics>("/api/analytics");

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <div>
        <h1>Analytics</h1>
        <p className="text-[13px] text-muted-foreground">
          Review-workflow health (PRD I.8): control, throughput, and sourcing across all
          draft lineages.
        </p>
      </div>

      {loading && <Skeleton className="h-32 w-full rounded-lg" />}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard tone="info" icon={FileText} label="Drafts" value={data.total_drafts} sub="lineages" />
            <StatCard tone="success" icon={CheckCircle2} label="Approved rate" value={pct(data.approved_rate)} sub="reached Approved" />
            <StatCard
              tone="neutral"
              icon={Clock}
              label="Research → approved"
              value={data.median_research_to_approved_hours === null ? "—" : `${data.median_research_to_approved_hours}h`}
              sub="median"
            />
            <StatCard tone="warning" icon={ShieldCheck} label="Sourcing rate" value={pct(data.sourcing_rate)} sub={`${data.claims_resolved}/${data.claims_flagged} claims`} />
          </div>

          <Card className="p-5">
            <h3 className="mb-3 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
              Drafts by review state
            </h3>
            {Object.keys(data.by_state).length === 0 ? (
              <p className="text-[13px] text-muted-foreground">No drafts yet.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {Object.entries(data.by_state).map(([state, n]) => (
                  <span key={state} className="rounded-full bg-secondary px-3 py-1 text-[12px] text-foreground">
                    {state} · <strong>{n}</strong>
                  </span>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
