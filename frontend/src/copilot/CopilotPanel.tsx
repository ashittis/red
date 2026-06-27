import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  PanelRightClose, PanelRightOpen, Sparkles, Send, Check, X, Archive,
  RotateCcw, Loader2, AlertTriangle, ShieldCheck, Link2, Link2Off, Landmark,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import type { CopilotResult, DraftDetail, DraftState } from "../types";
import { useCopilot } from "./context";

// Allowed review transitions per state (mirrors backend schema.TRANSITIONS). The backend
// is the source of truth and re-checks RBAC + invariants; this only decides which buttons
// to show. Labels are reviewer-facing.
const TRANSITIONS: Record<DraftState, { to: DraftState; label: string; tone: string }[]> = {
  Generated: [{ to: "InReview", label: "Submit for review", tone: "primary" }],
  InReview: [
    { to: "Approved", label: "Approve", tone: "success" },
    { to: "Rejected", label: "Reject", tone: "danger" },
    { to: "Generated", label: "Redirect", tone: "muted" },
  ],
  Revised: [{ to: "InReview", label: "Re-submit", tone: "primary" }],
  Approved: [{ to: "Archived", label: "Archive", tone: "muted" }],
  Rejected: [],
  Archived: [],
};

// Mutating drafting actions (create a new version) + the read action.
const MUTATING = ["redraft", "shorten", "expand", "change_tone", "add_humor", "reframe"];
const READ = ["summarize"];

function notifyDraftChanged() {
  window.dispatchEvent(new Event("red-draft-changed"));
}

export default function CopilotPanel() {
  const { ctx } = useCopilot();
  const { pathname } = useLocation();
  const storageKey = `red_copilot_collapsed:${pathname}`;
  const [collapsed, setCollapsed] = useState<boolean>(
    () => localStorage.getItem(storageKey) === "1",
  );
  useEffect(() => {
    setCollapsed(localStorage.getItem(storageKey) === "1");
  }, [storageKey]);
  const toggle = () => {
    setCollapsed((c) => {
      const next = !c;
      localStorage.setItem(storageKey, next ? "1" : "0");
      return next;
    });
  };

  const draftId = ctx.draft_id ?? null;
  const [draft, setDraft] = useState<DraftDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState<string | null>(null);
  const [guidance, setGuidance] = useState("");
  const [reason, setReason] = useState("");

  const loadDraft = useCallback(() => {
    if (!draftId) {
      setDraft(null);
      return;
    }
    api
      .get<DraftDetail>(`/api/drafts/${draftId}`)
      .then((d) => setDraft(d))
      .catch((e) => setError(e.message ?? "failed to load draft"));
  }, [draftId]);

  useEffect(() => {
    setText(null);
    setError(null);
    loadDraft();
  }, [loadDraft]);

  const runAction = async (action: string) => {
    if (!draftId) return;
    setBusy(true);
    setError(null);
    setText(null);
    try {
      const params =
        action === "change_tone" ? { tone: guidance } :
        action === "reframe" ? { framing: guidance } :
        action === "add_humor" ? { level: guidance } : {};
      const res = await api.post<CopilotResult>("/api/copilot/act", {
        action, context: ctx, params,
      });
      if (res.kind === "text") setText(res.text ?? "");
      else if (res.kind === "version") notifyDraftChanged(); // new version; pages + panel reload
      // kind === "citations" only updates provenance — just reload the focused draft.
      loadDraft();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "action failed");
    } finally {
      setBusy(false);
    }
  };

  const runParliament = async () => {
    if (!draftId) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/api/drafts/${draftId}/parliament`, {});
      notifyDraftChanged(); // new speech lineage created from the approved brief
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "parliament draft failed");
    } finally {
      setBusy(false);
    }
  };

  const runTransition = async (to: DraftState) => {
    if (!draftId) return;
    if (to === "Rejected" && !reason.trim()) {
      setError("A reason is required to reject.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.post(`/api/drafts/${draftId}/transition`, {
        to_state: to, reason: reason.trim() || undefined,
      });
      setReason("");
      notifyDraftChanged();
      loadDraft();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "transition failed");
    } finally {
      setBusy(false);
    }
  };

  if (collapsed) {
    return (
      <div className="hidden md:flex w-11 shrink-0 flex-col items-center border-l border-border bg-card py-3">
        <button
          onClick={toggle}
          className="flex h-8 w-8 items-center justify-center rounded-md text-primary hover:bg-primary/10"
          aria-label="Open copilot"
          title="Open copilot"
        >
          <PanelRightOpen size={18} strokeWidth={1.5} />
        </button>
        <Sparkles size={16} className="mt-3 text-primary/60" />
      </div>
    );
  }

  const transitions = draft ? TRANSITIONS[draft.state] : [];

  return (
    <aside className="hidden md:flex w-[380px] shrink-0 flex-col border-l border-border bg-card">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles size={16} className="text-primary" />
          <span className="text-[13px] font-semibold text-foreground">Copilot</span>
        </div>
        <button
          onClick={toggle}
          className="flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground hover:bg-secondary"
          aria-label="Collapse copilot"
        >
          <PanelRightClose size={16} strokeWidth={1.5} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
        {!draftId && (
          <p className="text-[12px] leading-relaxed text-muted-foreground">
            Select a draft to redraft, adjust tone, summarize, or move it through review.
            The copilot proposes — only a reviewer approves.
          </p>
        )}

        {draftId && draft && (
          <>
            <div className="rounded-lg border border-border bg-background px-3 py-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] uppercase tracking-wide text-muted-foreground">
                  Draft · v{draft.version}
                </span>
                <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary">
                  {draft.state}
                </span>
              </div>
              {draft.body.speech_ta && (
                <p className="mt-2 line-clamp-3 font-tamil text-[13px] text-foreground">
                  {draft.body.speech_ta}
                </p>
              )}
              {draft.ai_assisted && (
                <p className="mt-1 text-[10px] italic text-muted-foreground">AI-assisted draft</p>
              )}
            </div>

            {/* unsourced-claim warning (provenance gate, R-GR-1) */}
            {draft.citations.some((c) => c.flagged && !c.resolved) && (
              <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-[12px] text-foreground">
                <AlertTriangle size={14} className="mt-0.5 shrink-0 text-warning" />
                <span>Unsourced claims must be resolved before this draft can be approved.</span>
              </div>
            )}

            {/* drafting actions */}
            <div>
              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                Drafting
              </h4>
              <input
                value={guidance}
                onChange={(e) => setGuidance(e.target.value)}
                placeholder="Guidance for tone / reframe (optional)"
                className="mb-2 w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-[12px] outline-none focus:border-primary"
              />
              <div className="flex flex-wrap gap-1.5">
                {MUTATING.map((a) => (
                  <button
                    key={a}
                    disabled={busy}
                    onClick={() => runAction(a)}
                    className="rounded-md border border-border bg-background px-2.5 py-1 text-[12px] text-foreground hover:border-primary hover:text-primary disabled:opacity-50"
                  >
                    {a.replace(/_/g, " ")}
                  </button>
                ))}
                {READ.map((a) => (
                  <button
                    key={a}
                    disabled={busy}
                    onClick={() => runAction(a)}
                    className="rounded-md border border-dashed border-border bg-background px-2.5 py-1 text-[12px] text-muted-foreground hover:border-primary hover:text-primary disabled:opacity-50"
                  >
                    {a}
                  </button>
                ))}
              </div>
            </div>

            {text && (
              <div className="rounded-lg border border-border bg-background px-3 py-2 text-[12px] leading-relaxed text-foreground">
                {text}
              </div>
            )}

            {/* provenance / citations (R-GR-1) */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Provenance
                </h4>
                <button
                  disabled={busy}
                  onClick={() => runAction("cite_sources")}
                  className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-0.5 text-[11px] text-foreground hover:border-primary hover:text-primary disabled:opacity-50"
                >
                  <ShieldCheck size={12} /> cite sources
                </button>
              </div>
              {draft.citations.length === 0 ? (
                <p className="text-[11px] text-muted-foreground">
                  No claims checked yet. Run “cite sources” to extract and source factual claims.
                </p>
              ) : (
                <ul className="space-y-1.5">
                  {draft.citations.map((c) => (
                    <li key={c.id} className="flex items-start gap-2 text-[11px]">
                      {c.resolved ? (
                        <Link2 size={13} className="mt-0.5 shrink-0 text-success" />
                      ) : (
                        <Link2Off size={13} className="mt-0.5 shrink-0 text-danger" />
                      )}
                      <span className="text-foreground">
                        {c.claim_span}
                        {c.resolved && c.source_ref && (
                          <span className="text-muted-foreground"> · {c.source_ref}</span>
                        )}
                        {!c.resolved && <span className="text-danger"> · unsourced</span>}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {/* Parliament-ready path: only from an APPROVED research brief (R-IS-3) */}
            {draft.type === "research_brief" && (
              <div className="rounded-lg border border-primary/20 bg-primary/5 px-3 py-2.5">
                <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-primary">
                  <Landmark size={13} /> Research brief
                </div>
                {draft.state === "Approved" ? (
                  <button
                    disabled={busy}
                    onClick={runParliament}
                    className="inline-flex items-center gap-1.5 rounded-md bg-primary px-2.5 py-1 text-[12px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
                  >
                    <Landmark size={13} /> Generate Parliament draft
                  </button>
                ) : (
                  <p className="text-[11px] text-muted-foreground">
                    Approve this brief to unlock the Parliament-ready draft (the fact-check gate).
                  </p>
                )}
              </div>
            )}

            {/* review transitions */}
            {transitions.length > 0 && (
              <div>
                <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Review
                </h4>
                {draft.state === "InReview" && (
                  <input
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="Reason (required to reject)"
                    className="mb-2 w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-[12px] outline-none focus:border-primary"
                  />
                )}
                <div className="flex flex-wrap gap-1.5">
                  {transitions.map((t) => (
                    <button
                      key={t.to}
                      disabled={busy}
                      onClick={() => runTransition(t.to)}
                      className={transitionClass(t.tone)}
                    >
                      {transitionIcon(t.to)} {t.label}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* audit trail */}
            {draft.audit_trail.length > 0 && (
              <div>
                <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Audit trail
                </h4>
                <ul className="space-y-1">
                  {draft.audit_trail.map((e) => (
                    <li key={e.id} className="text-[11px] text-muted-foreground">
                      <span className="text-foreground">{e.to_state}</span>
                      {e.from_state ? ` ← ${e.from_state}` : ""} · {e.actor}
                      {e.reason ? ` · ${e.reason}` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}

        {busy && (
          <div className="flex items-center gap-2 text-[12px] text-muted-foreground">
            <Loader2 size={14} className="animate-spin" /> Working…
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-[12px] text-danger">
            {error}
          </div>
        )}
      </div>
    </aside>
  );
}

function transitionClass(tone: string): string {
  const base =
    "inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[12px] disabled:opacity-50 ";
  if (tone === "success") return base + "bg-success/15 text-success hover:bg-success/25";
  if (tone === "danger") return base + "bg-danger/15 text-danger hover:bg-danger/25";
  if (tone === "primary") return base + "bg-primary/15 text-primary hover:bg-primary/25";
  return base + "border border-border text-muted-foreground hover:bg-secondary";
}

function transitionIcon(to: DraftState) {
  const size = 13;
  if (to === "Approved") return <Check size={size} />;
  if (to === "Rejected") return <X size={size} />;
  if (to === "Archived") return <Archive size={size} />;
  if (to === "Generated") return <RotateCcw size={size} />;
  return <Send size={size} />;
}
