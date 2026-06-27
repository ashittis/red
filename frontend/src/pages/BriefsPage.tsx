import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Workflow } from "lucide-react";
import type { Brief } from "../types";
import { useApi } from "../hooks/useApi";
import { api, ApiError } from "../api/client";
import BriefCard from "../components/BriefCard";
import BriefModal from "../components/BriefModal";
import { PageHeader } from "../components/StatCard";
import { Button } from "../components/ui/button";
import { Switch } from "../components/ui/switch";
import { Skeleton } from "../components/ui/skeleton";
import { cn } from "../components/ui/utils";

function Column({
  title,
  tone,
  briefs,
  onOpen,
}: {
  title: string;
  tone: "flagged" | "validated";
  briefs: Brief[];
  onOpen: (id: string) => void;
}) {
  return (
    <div className="flex w-full flex-col">
      <div className="mb-3 flex items-center gap-2">
        <span className={cn("h-2.5 w-2.5 rounded-full", tone === "flagged" ? "bg-warning" : "bg-success")} />
        <h2 className={cn("text-[14px] font-semibold", tone === "flagged" ? "text-warning" : "text-foreground")}>{title}</h2>
        <span className="rounded-full bg-secondary px-2 py-0.5 text-[11px] text-muted-foreground tabular-nums">{briefs.length}</span>
      </div>
      <div className="space-y-3">
        {briefs.map((b) => (
          <BriefCard key={b.id} brief={b} onClick={() => onOpen(b.id)} />
        ))}
        {briefs.length === 0 && (
          <div className="rounded-lg border border-dashed border-border px-4 py-8 text-center text-[13px] text-muted-foreground">none</div>
        )}
      </div>
    </div>
  );
}

export default function BriefsPage() {
  const { data, loading, error, reload } = useApi<Brief[]>("/api/briefs");
  const [params, setParams] = useSearchParams();
  const [highOnly, setHighOnly] = useState(false);
  const [running, setRunning] = useState(false);
  const [runMsg, setRunMsg] = useState<string | null>(null);

  const briefs = useMemo(() => {
    let l = data ?? [];
    if (highOnly) l = l.filter((b) => b.salience === "high");
    return l;
  }, [data, highOnly]);

  const flagged = briefs.filter((b) => b.status === "flagged");
  const validated = briefs.filter((b) => b.status === "validated");
  const ordered = [...flagged, ...validated];

  const openId = params.get("brief");
  const openIndex = ordered.findIndex((b) => b.id === openId);

  const open = (id: string) => setParams((p) => { p.set("brief", id); return p; });
  const close = () => setParams((p) => { p.delete("brief"); return p; });
  const go = (d: number) => { const n = ordered[openIndex + d]; if (n) open(n.id); };

  async function runBriefs() {
    setRunning(true);
    setRunMsg(null);
    try {
      const summary = await api.post<Record<string, number>>("/api/briefs/run");
      setRunMsg(`Run complete — ${summary.generated ?? 0} generated, ${summary.flagged ?? 0} flagged.`);
      reload();
    } catch (e) {
      setRunMsg(e instanceof ApiError && e.status === 409 ? "A briefs run is already in progress." : `Run failed: ${(e as Error).message}`);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader
        title="Briefs"
        subtitle="Layer 2 narrative briefs — validated against DMK ideology."
        actions={
          <>
            <label className="flex items-center gap-2 text-[12px] text-muted-foreground">
              <Switch checked={highOnly} onCheckedChange={setHighOnly} />
              High salience
            </label>
            <Button onClick={runBriefs} disabled={running}>
              <Workflow /> {running ? "Running…" : "Run briefs"}
            </Button>
          </>
        }
      />

      {runMsg && <div className="rounded-lg border border-border bg-card px-4 py-2 text-[13px] text-foreground shadow-sm">{runMsg}</div>}
      {error && <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">{error}</div>}

      {loading && (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-40 rounded-lg" />)}
        </div>
      )}

      {data && data.length === 0 && (
        <div className="rounded-xl border border-dashed border-border bg-card/50 px-6 py-12 text-center">
          <p className="text-[16px] font-semibold text-foreground">No briefs yet</p>
          <p className="mx-auto mt-2 max-w-md text-[13px] text-muted-foreground">
            Run Layer 2 (the “Run briefs” button) once Layer 1 has ingested articles, and validated briefs will appear here.
          </p>
        </div>
      )}

      {data && data.length > 0 && (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <Column title="Needs Review" tone="flagged" briefs={flagged} onOpen={open} />
          <Column title="Validated" tone="validated" briefs={validated} onOpen={open} />
        </div>
      )}

      {openId && (
        <BriefModal
          briefId={openId}
          onClose={close}
          onPrev={openIndex > 0 ? () => go(-1) : undefined}
          onNext={openIndex >= 0 && openIndex < ordered.length - 1 ? () => go(1) : undefined}
        />
      )}
    </div>
  );
}
