import { useEffect, useState } from "react";
import { FileText, Sparkles, Loader2, BookOpen } from "lucide-react";
import type { Draft, LeaderRosterItem, CopilotResult } from "../types";
import { useApi } from "../hooks/useApi";
import { api, ApiError } from "../api/client";
import { useCopilot } from "../copilot/context";
import { Card } from "../components/ui/card";
import { Skeleton } from "../components/ui/skeleton";
import { topicLabel, shortDate } from "../lib/format";

// State -> badge tone (matches the workflow colours used in the copilot panel).
function stateClass(state: string): string {
  if (state === "Approved") return "bg-success/15 text-success";
  if (state === "Rejected") return "bg-danger/15 text-danger";
  if (state === "InReview" || state === "Revised") return "bg-warning/15 text-warning";
  return "bg-primary/10 text-primary";
}

function NewDraftForm({ onCreated }: { onCreated: (id: string) => void }) {
  const { data: leaders } = useApi<LeaderRosterItem[]>("/api/leaders");
  const [leaderId, setLeaderId] = useState("");
  const [topic, setTopic] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (leaders && leaders.length > 0 && !leaderId) setLeaderId(leaders[0].id);
  }, [leaders, leaderId]);

  const run = async (path: string) => {
    if (!leaderId || !topic.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      const res = await api.post<CopilotResult>(path, { leader_id: leaderId, topic: topic.trim() });
      setTopic("");
      if (res.version) onCreated(res.version.id);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "generation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="p-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <label className="flex-1">
          <span className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-muted-foreground">Leader</span>
          <select
            value={leaderId}
            onChange={(e) => setLeaderId(e.target.value)}
            className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-[13px] outline-none focus:border-primary"
          >
            {(leaders ?? []).map((l) => (
              <option key={l.id} value={l.id}>{l.name}</option>
            ))}
          </select>
        </label>
        <label className="flex-[2]">
          <span className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-muted-foreground">Topic</span>
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g. education_policy"
            className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-[13px] outline-none focus:border-primary"
          />
        </label>
        <div className="flex gap-2">
          <button
            disabled={busy || !leaderId || !topic.trim()}
            onClick={() => run("/api/drafts/research")}
            className="inline-flex items-center justify-center gap-1.5 rounded-md border border-border bg-card px-3 py-1.5 text-[13px] font-medium text-foreground hover:border-primary hover:text-primary disabled:opacity-50"
            title="Generate a sourced research brief to review before drafting a speech"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : <BookOpen size={14} />} Deep research
          </button>
          <button
            disabled={busy || !leaderId || !topic.trim()}
            onClick={() => run("/api/drafts/generate")}
            className="inline-flex items-center justify-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-[13px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Generate
          </button>
        </div>
      </div>
      {err && <p className="mt-2 text-[12px] text-danger">{err}</p>}
    </Card>
  );
}

export default function DraftsPage() {
  const { data, loading, error, reload } = useApi<Draft[]>("/api/drafts");
  const [selected, setSelected] = useState<string | null>(null);
  const { setContext } = useCopilot();

  // Reload the list whenever the copilot panel mutates or transitions a draft.
  useEffect(() => {
    window.addEventListener("red-draft-changed", reload);
    return () => window.removeEventListener("red-draft-changed", reload);
  }, [reload]);

  // Default-select the first draft once loaded.
  useEffect(() => {
    if (data && data.length > 0 && !selected) setSelected(data[0].id);
  }, [data, selected]);

  // Publish the focused draft to the copilot (Context Object). Reset on unmount.
  const selectedDraft = data?.find((d) => d.id === selected) ?? null;
  useEffect(() => {
    if (selectedDraft) {
      setContext({
        screen: "draft",
        draft_id: selectedDraft.id,
        leader_id: selectedDraft.leader_id,
        issue_id: selectedDraft.issue_id,
        projection_id: selectedDraft.projection_id,
      });
    }
    return () => setContext({ screen: "draft" });
  }, [selectedDraft, setContext]);

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <div>
        <h1>Drafts</h1>
        <p className="text-[13px] text-muted-foreground">
          Speeches and statements moving through review. Use the copilot panel to redraft,
          adjust, and move a draft through the approval gate.
        </p>
      </div>

      <NewDraftForm
        onCreated={(id) => {
          reload();
          setSelected(id);
        }}
      />

      {loading && <Skeleton className="h-40 w-full rounded-lg" />}
      {error && (
        <div className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-[13px] text-danger">
          {error}
        </div>
      )}

      {data && data.length === 0 && (
        <Card className="p-8 text-center text-[13px] text-muted-foreground">
          No drafts yet. Seed them from leader briefs:{" "}
          <code className="rounded bg-secondary px-1.5 py-0.5">
            python -u backend/scripts/run_seed_drafts.py
          </code>
        </Card>
      )}

      {data && data.length > 0 && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[320px_1fr]">
          {/* draft list */}
          <ul className="overflow-hidden rounded-lg border border-border bg-card">
            {data.map((d) => (
              <li key={d.id}>
                <button
                  onClick={() => setSelected(d.id)}
                  className={`flex w-full items-center justify-between gap-2 border-b border-border px-3 py-2.5 text-left last:border-0 transition-colors ${
                    selected === d.id ? "bg-primary/5" : "hover:bg-secondary/40"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      {d.type === "research_brief" && (
                        <span className="rounded bg-secondary px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wide text-muted-foreground">
                          brief
                        </span>
                      )}
                      <span className="truncate text-[13px] font-medium text-foreground">
                        {topicLabel(d.primary_topic) || d.leader_id}
                      </span>
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {d.leader_id} · v{d.version} · {shortDate(d.created_at)}
                    </div>
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${stateClass(d.state)}`}>
                    {d.state}
                  </span>
                </button>
              </li>
            ))}
          </ul>

          {/* selected draft body */}
          <Card className="p-5">
            {selectedDraft ? (
              <div className="space-y-5">
                {selectedDraft.body.positioning && (
                  <div>
                    <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                      Positioning
                    </h3>
                    <p className="text-[13px] leading-relaxed text-foreground">
                      {selectedDraft.body.positioning}
                    </p>
                  </div>
                )}
                <div>
                  <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    Draft speech (Tamil) · v{selectedDraft.version}
                  </h3>
                  <div className="rounded-xl border border-primary/20 bg-primary/5 p-5">
                    <p className="whitespace-pre-line font-tamil text-xl font-medium leading-relaxed text-foreground">
                      {selectedDraft.body.speech_ta || "—"}
                    </p>
                  </div>
                  {selectedDraft.body.speech_en_gloss && (
                    <p className="mt-3 whitespace-pre-line text-[13px] italic leading-relaxed text-muted-foreground">
                      {selectedDraft.body.speech_en_gloss}
                    </p>
                  )}
                </div>
                {(selectedDraft.body.talking_points?.length ?? 0) > 0 && (
                  <div>
                    <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                      Talking points
                    </h3>
                    <ul className="space-y-2">
                      {selectedDraft.body.talking_points!.map((tp, i) => (
                        <li key={i} className="rounded-lg border border-border bg-card px-3 py-2">
                          <p className="font-tamil text-base text-foreground">{tp.ta}</p>
                          {tp.en && <p className="mt-0.5 text-[11px] italic text-muted-foreground">{tp.en}</p>}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2 py-12 text-center text-[13px] text-muted-foreground">
                <FileText size={20} /> Select a draft to review.
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
