import { useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Brief } from "../types";
import { useApi } from "../hooks/useApi";
import { Dialog, DialogContent } from "./ui/dialog";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Progress } from "./ui/progress";
import { Skeleton } from "./ui/skeleton";
import StatusBadge from "./StatusBadge";
import { shortDate, sourceInitials, topicLabel } from "../lib/format";

// Bold rival mentions so the threat actors stand out.
function highlightEntities(text: string): ReactNode[] {
  const parts = (text ?? "").split(/(AIADMK|BJP|TVK)/g);
  return parts.map((p, i) =>
    p === "AIADMK" || p === "BJP" || p === "TVK" ? (
      <strong key={i} className="font-semibold text-primary">
        {p}
      </strong>
    ) : (
      <span key={i}>{p}</span>
    ),
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-border pt-4">
      <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{title}</h3>
      {children}
    </section>
  );
}

export default function BriefModal({
  briefId,
  onClose,
  onPrev,
  onNext,
}: {
  briefId: string;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
}) {
  const { data: brief, loading } = useApi<Brief>(`/api/briefs/${briefId}`, [briefId]);
  const [note, setNote] = useState("");
  const [notes, setNotes] = useState<string[]>([]);
  const ideo = brief?.ideology ?? {};
  const conf = Math.round((ideo.confidence ?? 0) * 100);

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto p-0" aria-describedby={undefined}>
        {loading || !brief ? (
          <div className="p-7 space-y-3">
            <Skeleton className="h-6 w-2/3" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : (
          <div className="p-7">
            {/* header */}
            <div className="mb-4 flex items-start justify-between gap-3">
              <h2 className="text-[18px] font-semibold leading-snug text-foreground pr-6">
                {brief.significance.split(/(?<=[.!?])\s/)[0]}
              </h2>
              <div className="flex items-center gap-1 shrink-0">
                <Button variant="ghost" size="icon" onClick={onPrev} disabled={!onPrev} aria-label="Previous">
                  <ChevronLeft />
                </Button>
                <Button variant="ghost" size="icon" onClick={onNext} disabled={!onNext} aria-label="Next">
                  <ChevronRight />
                </Button>
              </div>
            </div>

            {/* metadata */}
            <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-[13px]">
              <span className="text-muted-foreground">
                Topic: <span className="font-medium text-foreground">{topicLabel(brief.primary_topic)}</span>
              </span>
              <StatusBadge status={brief.status} />
              {brief.generation_model && <span className="text-[11px] text-muted-foreground">via {brief.generation_model}</span>}
            </div>

            {/* tags */}
            <div className="mb-4 flex flex-wrap gap-1.5">
              {brief.policy_areas.map((p) => (
                <Badge key={p} variant="outline" className="text-primary border-primary/30">
                  {p.replace(/_/g, " ")}
                </Badge>
              ))}
              {brief.constituency_tags.map((c) => (
                <Badge key={c} variant="secondary">
                  {c}
                </Badge>
              ))}
            </div>

            {/* confidence */}
            <div className="mb-5">
              <div className="mb-1 flex justify-between text-[11px] text-muted-foreground">
                <span>Ideology confidence</span>
                <span className="font-mono tabular-nums font-medium text-foreground">{conf}%</span>
              </div>
              <Progress value={conf} className="h-2" />
            </div>

            <div className="space-y-5">
              {/* source articles */}
              <Section title={`Source articles (${brief.n_articles})`}>
                <div className="mb-2 text-[11px] text-muted-foreground">
                  {brief.window_start && brief.window_end ? `${shortDate(brief.window_start)} – ${shortDate(brief.window_end)} · ` : ""}
                  aggregate DMK relevance {Math.round((brief.agg_relevance ?? 0) * 100)}%
                </div>
                <ul className="divide-y divide-border rounded-lg border border-border">
                  {brief.source_names.map((s, i) => (
                    <li key={i} className="flex items-center gap-3 px-3 py-2">
                      <span className="flex h-7 w-7 items-center justify-center rounded-full bg-muted-foreground text-[10px] font-bold text-white">
                        {sourceInitials(s)}
                      </span>
                      <span className="text-[13px] text-foreground">{s}</span>
                    </li>
                  ))}
                </ul>
              </Section>

              {/* significance */}
              <Section title="Political significance for DMK">
                <p className="whitespace-pre-line text-[13px] leading-relaxed text-foreground">{brief.significance}</p>
              </Section>

              {/* SIGNATURE — Tamil frame */}
              <Section title="Recommended frame — what DMK should say">
                <div className="rounded-xl border border-primary/20 bg-primary/5 p-5">
                  <p className="font-tamil text-2xl font-medium leading-relaxed text-foreground">{brief.recommended_frame?.ta || "—"}</p>
                  {brief.recommended_frame?.en && (
                    <p className="mt-3 border-t border-primary/15 pt-3 text-[13px] italic text-muted-foreground">
                      {brief.recommended_frame.en}
                    </p>
                  )}
                </div>
              </Section>

              {/* opposition risk */}
              <Section title="Opposition / rival risk (TVK governing + AIADMK/BJP)">
                <p className="whitespace-pre-line text-[13px] leading-relaxed text-foreground">{highlightEntities(brief.opposition_risk)}</p>
              </Section>

              {/* ideology thread */}
              <Section title="Ideology validation (Layer 0)">
                <div className="rounded-lg bg-secondary p-3 text-[13px] text-foreground">
                  <div className="mb-1 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    <span className="rounded bg-foreground/10 px-1.5 py-0.5">system</span>
                    verdict: {ideo.verdict ?? (ideo.error ? "error" : "—")}
                    {typeof ideo.confidence === "number" && ` · ${Math.round(ideo.confidence * 100)}%`}
                  </div>
                  <p className="leading-relaxed">{ideo.explanation || ideo.error || "No verdict recorded."}</p>
                </div>

                {(ideo.retrieved_positions ?? []).length > 0 && (
                  <div className="mt-3 space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Checked against</div>
                    {ideo.retrieved_positions!.map((p) => (
                      <div key={p.id} className="rounded-lg border border-border bg-card px-3 py-2 text-[13px]">
                        <div className="mb-0.5 flex items-center gap-2 text-[11px] text-muted-foreground">
                          {p.strength && <Badge variant="secondary">{p.strength}</Badge>}
                          <span>{p.topic}</span>
                          {p.source_title && <span>· {p.source_title}</span>}
                        </div>
                        <p className="text-foreground">{p.position}</p>
                      </div>
                    ))}
                  </div>
                )}

                {/* reviewer note (local-only) */}
                <div className="mt-4">
                  {notes.map((n, i) => (
                    <div key={i} className="mb-2 rounded-lg bg-primary/5 px-3 py-2 text-[13px] text-foreground">
                      {n}
                    </div>
                  ))}
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (note.trim()) {
                        setNotes((ns) => [...ns, note.trim()]);
                        setNote("");
                      }
                    }}
                    className="flex gap-2"
                  >
                    <input
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="Add reviewer note (not yet persisted)…"
                      className="flex-1 rounded-md border border-border bg-card px-3 py-2 text-[13px] outline-none focus:border-primary"
                    />
                    <Button type="submit">Add</Button>
                  </form>
                </div>
              </Section>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
