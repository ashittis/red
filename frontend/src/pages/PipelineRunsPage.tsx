import { Workflow } from "lucide-react";
import type { PipelineRun } from "../types";
import { useApi } from "../hooks/useApi";
import { PageHeader } from "../components/StatCard";
import { cn } from "../components/ui/utils";
import { Skeleton } from "../components/ui/skeleton";

const LAYER_LABEL: Record<string, string> = {
  ingestion: "Layer 1 · Ingestion",
  narrative: "Layer 2 · Narrative",
  leader: "Layer 3 · Leader",
  social: "Layer 4 · Social",
};

export default function PipelineRunsPage() {
  const { data, loading, error } = useApi<PipelineRun[]>("/api/pipeline-runs");

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader title="Pipeline Runs" subtitle="Most recent run of each layer, from its manifest." />

      {loading && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-32 rounded-lg" />)}
        </div>
      )}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {data && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {data.map((r) => {
            const never = r.status === "never_run";
            return (
              <div
                key={r.layer}
                className={cn("relative overflow-hidden rounded-lg border p-4 flex flex-col gap-2", never ? "bg-card border-border" : "bg-primary/10 border-primary/20")}
              >
                <div className="flex items-center justify-between">
                  <p className="text-[11px] uppercase tracking-[0.04em] text-muted-foreground font-medium">{LAYER_LABEL[r.layer] ?? r.layer}</p>
                  <Workflow size={13} strokeWidth={1.5} className={never ? "text-muted-foreground" : "text-primary"} />
                </div>
                <p className="text-[26px] font-semibold font-mono tabular-nums tracking-[-0.02em] leading-none text-foreground">{r.item_count}</p>
                <p className="text-[11px] text-muted-foreground">items last run</p>
                <div className="mt-1 flex items-center gap-2 text-[11px]">
                  <span className={cn("h-2 w-2 rounded-full", never ? "bg-muted-foreground" : "bg-success")} />
                  <span className="text-muted-foreground">{never ? "never run" : r.last_run_at ? new Date(r.last_run_at).toLocaleString() : "—"}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
