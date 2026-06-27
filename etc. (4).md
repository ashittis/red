# RED — Human-in-the-Loop Drafting Copilot
### Product Requirements & System Architecture

**Status:** Draft v0.1 · **Owner:** Lorven AI Studio · **Audience:** RED product + engineering (IT/comms team is the end user)
**Companion docs:** `RED_DOCUMENTATION.md` (feature narrative), Layer-0 ideology corpus (retrieval substrate)

---

## 0. Reading guide

This document has two parts. **Part I (PRD)** defines *what* we are building and the rules it must obey. **Part II (Architecture)** defines *how* it is assembled and where it plugs into the Layer-0 corpus. The two share one vocabulary (Section I.4). If you only read one thing, read **I.6 (Review & Approval Model)** — it is the spine that the rest hangs on, because everything this product emits can leave the building under a real leader's name.

---

# PART I — PRODUCT REQUIREMENTS

## I.1 Summary

RED today is highly autonomous. This module re-centres it on a **human-in-the-loop** comms workflow: the platform researches, aggregates, and drafts; a trained team reviews, refines, and approves before anything is used. It delivers (a) a **persistent copilot** available on every screen, (b) a **Leaders** intelligence-and-drafting workflow, (c) a **News** developments-and-positioning workflow, and (d) an **Issue archive / deep-research** path that turns a topic like the Kaveri dispute into a sourced, Parliament-ready draft in the leader's voice.

The non-obvious dependency: this module is the primary consumer of the Layer-0 corpus we just built. "Match the leader's voice" and "surface previous speeches" are retrieval problems against that corpus, not prompt-engineering tricks.

## I.2 Problem & motivation

- The current system produces outputs with no structured point of human control, which is unacceptable for political speech that carries legal, reputational, and electoral consequences.
- Researchers and writers context-switch across tools (news monitoring, archives, drafting, review) and lose the thread between them.
- "Voice" and "positioning" are applied inconsistently because there is no shared, retrievable source of a leader's prior language and stances.

## I.3 Goals & non-goals

**Goals**
1. Put a human approval gate between AI generation and any external use, with a full audit trail.
2. Collapse research → positioning → drafting → review into one continuous surface.
3. Make a leader's voice and positioning reproducible by grounding generation in the Layer-0 corpus.
4. Ship a copilot that is context-aware to the current screen and never makes the user lose their place.

**Non-goals (v1)**
- No autonomous publishing to any external channel. The product's output boundary is an *approved internal draft*; distribution is out of scope.
- No opponent-account monitoring beyond public news. No covert/audience-segmented messaging, no synthetic personas, no automated social posting.
- No real-time fact verification of breaking claims beyond surfacing and citing sources for a human to judge.

## I.4 Vocabulary (shared with Part II)

| Term | Meaning |
|---|---|
| **Leader** | A real public figure the org represents; has a *voice profile* and *position record*. |
| **Issue** | A durable topic (e.g. Kaveri water dispute) with a development timeline. |
| **Development / NewsItem** | A dated, sourced event attached to one or more Issues. |
| **Context Object** | The structured "where the user is" payload the copilot reads (Section II.5). |
| **Draft** | A generated artifact (speech, statement, response) moving through review states. |
| **Projection** | How a Leader is positioned on an Issue (stance, tone, framing) — an editable object, not free text. |
| **Citation** | A claim-level link from draft text back to a corpus doc or news source. |
| **Review State** | Where a Draft sits in the approval state machine (Section I.6). |

## I.5 Feature requirements

### I.5.1 Copilot layer (cross-cutting)

- **R-CP-1** Persistent assistant on every screen via a side panel (360–420px, collapse-not-dismiss, state persisted per screen).
- **R-CP-2** Context-aware: the copilot reads the active **Context Object** and scopes its actions to it (which leader, issue, news item, or draft is in focus).
- **R-CP-3** Contextual actions surfaced on open, varying by screen: `redraft`, `shorten`, `expand`, `change tone`, `add humor`, `reframe`, `adjust projection`, `summarize`, `regenerate`, `cite sources`.
- **R-CP-4** Every copilot action that alters a Draft creates a new Draft *version* (never silent in-place mutation) so review history is intact.
- **R-CP-5** The copilot can *propose* but cannot *approve*. Approval is a human-only action (see I.6).

### I.5.2 Leaders workflow

- **R-LD-1** Per-leader dashboard: related news, media coverage, public statements, narrative projections, contextual insights — each item sourced and dated.
- **R-LD-2** "Draft next speech" action assembles a Draft from: leader voice profile (corpus) + relevant developments + current Projection on the chosen Issue.
- **R-LD-3** Voice profile is built from the leader's own prior speeches/writings in the corpus and is inspectable (the user can see *why* the draft sounds the way it does).
- **R-LD-4** Reviewer can refine, approve, reject, or redirect at every stage (hard transitions, not soft edits).

### I.5.3 News workflow

- **R-NW-1** Aggregate relevant developments into an interactive feed, grouped by Issue.
- **R-NW-2** Team can act on an item: open in copilot, attach to an Issue, or start a Draft.
- **R-NW-3** Positioning controls per item: **who** responds (which leader/spokesperson), **tone**, **framing**, **projection** — captured as a structured Projection object, then used to drive the Draft.
- **R-NW-4** Draft inherits the Projection; changing the Projection offers to regenerate.

### I.5.4 Issue archive / deep research

- **R-IS-1** Per-Issue timeline of developments, prior speeches, and media narratives, retrievable and filterable.
- **R-IS-2** "Deep research" produces a structured brief (history, key facts, prior positions, opposition framing) with **claim-level citations** — this brief is a first-class reviewable artifact, separate from the speech.
- **R-IS-3** "Generate Parliament-ready draft" consumes the brief + voice profile + Projection and emits a Draft that enters the review state machine like any other.
- **R-IS-4** Light humor is a tunable parameter on generation, bounded by the leader's voice profile, never default-on.

## I.6 Review & approval model (the spine)

Every Draft moves through an explicit state machine. There is no path from generation to external use that skips human approval.

```mermaid
stateDiagram-v2
    [*] --> Generated: AI drafts / copilot action
    Generated --> InReview: assigned to reviewer
    InReview --> Generated: redirect (regenerate w/ new guidance)
    InReview --> Revised: human edits
    Revised --> InReview: re-submit
    InReview --> Approved: reviewer approves (human-only)
    InReview --> Rejected: reviewer rejects (reason required)
    Approved --> Archived: used / superseded
    Rejected --> [*]
    Approved --> [*]
```

Rules:
- **Approve / Reject are human-only**, recorded with actor, timestamp, and (for reject) a reason.
- **Every transition is an immutable audit event.** "Who turned this draft into an approved statement" must always be answerable.
- **Approved ≠ published.** v1 stops at approved internal artifact; distribution is a separate, out-of-scope decision a human makes outside RED.
- Reviewers and approvers are distinct **roles** with distinct permissions (Section II.9).

## I.7 Guardrails & integrity requirements

These are engineering requirements, not policy garnish — they are what keeps a comms tool from becoming a liability for the leader it serves.

- **R-GR-1 Provenance on every claim.** Generated drafts carry claim-level citations to corpus docs or news sources. A draft with uncited factual assertions cannot reach `Approved`; the UI flags unsourced claims for the reviewer.
- **R-GR-2 No fabricated quotations.** The system must not attribute invented words to any person — allies or opponents. Quotes are inserted only when traceable to a cited source; everything else is the leader's own original framing. (Framing your side's position is legitimate; manufacturing a rival's words is the line that turns persuasion into disinformation and gets a leader sued.)
- **R-GR-3 Opponent representation is sourced, not imagined.** When a draft characterises an opponent's stance, it links to where that stance was actually stated.
- **R-GR-4 Fact-check gate.** "Parliament-ready" is a reviewed state, never a one-click output. The deep-research brief (R-IS-2) exists so facts are verified *before* they enter a speech.
- **R-GR-5 Audit & attribution.** Full draft lineage (every version, every actor, every approval) is retained and exportable.
- **R-GR-6 Internal AI-origin labelling.** Drafts are internally marked as AI-assisted with their source brief, so reviewers always know what they are signing off on.
- **R-GR-7 Scope limiter.** No generation of voter-facing factual claims about process (dates, procedures, eligibility) without a cited authoritative source.

## I.8 Success metrics

- **Control:** 100% of externally-usable drafts pass through `Approved`; 0 bypasses. (Hard invariant, monitored.)
- **Throughput:** median research-to-approved-draft time vs. current baseline (target ≥40% reduction).
- **Voice fidelity:** reviewer "voice acceptance" rate on first draft (target ≥60% need only light edits).
- **Sourcing:** % of factual claims in approved drafts with a resolved citation (target ≥95%).
- **Adoption:** copilot actions per active session; % of drafts initiated from the copilot vs. cold.

## I.9 Phasing

- **MVP:** Context Object + copilot panel with `summarize/redraft/tone`; Leaders dashboard (read) + single-source drafting; manual review state machine; audit log.
- **v1:** News workflow + Projection objects; corpus-grounded voice profiles; claim-level citations; full guardrail set.
- **v2:** Issue deep-research briefs; humor/projection tuning; voice-fidelity feedback loop; analytics.

## I.10 Open questions

1. Who are the named roles in the real team, and what is the minimum viable RBAC (Section II.9)?
2. Which news sources are in-scope for ingestion, and what are their licensing/ToS constraints?
3. Languages: Tamil + English drafting parity — is Tamil generation v1 or v2?
4. Does "voice profile" use only public corpus material, or also internal prior drafts? (Affects data governance.)
5. Retention policy for rejected drafts and audit events.

---

# PART II — SYSTEM ARCHITECTURE

## II.1 Overview

A Next.js front end hosts the copilot and the three workflows. A thin **Copilot Orchestrator** reads the Context Object and routes intent to backend services. Generation is a pipeline, not a single call: **research → assemble → draft → guardrail-check → cite → review**. The **Layer-0 corpus** is exposed through a Retrieval service in three distinct modes (voice, positioning, current).

```mermaid
flowchart TB
    subgraph FE[Frontend · Next.js / TS / Tailwind]
        UI[Leaders / News / Issue screens]
        CP[Copilot side-panel]
        UI <--> CTX[Context Object]
        CP <--> CTX
    end

    CP --> ORCH[Copilot Orchestrator]
    UI --> ORCH

    ORCH --> RET[Retrieval Service]
    ORCH --> ING[News Ingestion]
    ORCH --> DRA[Drafting Service]
    ORCH --> REV[Review / Workflow Service]

    DRA --> GRD[Guardrail + Provenance Service]
    DRA --> RET
    DRA --> LLM[(Claude API)]
    GRD --> LLM

    RET --> VDB[(Vector DB · Layer-0 corpus)]
    RET --> META[(Corpus metadata · Postgres)]
    ING --> NEWS[(News store)]
    REV --> AUD[(Audit log · append-only)]
    REV --> DOCS[(Drafts + versions)]

    classDef store fill:#2a0a0a,stroke:#a33,color:#fff
    class VDB,META,NEWS,AUD,DOCS store
```

## II.2 Components

- **Copilot Orchestrator** — stateless intent router. Input: `{action, context_object, params}`. Resolves the action to a service call, enforces that mutating actions create new Draft versions (R-CP-4), and that no action self-approves (R-CP-5).
- **Retrieval Service** — wraps the Layer-0 vector DB + metadata. Exposes three query modes (II.7). Returns passages *with* their corpus metadata so citations resolve.
- **News Ingestion** — scheduled fetch + normalise + Issue-tagging of public developments into the News store. Each item retains source URL, publisher, timestamp.
- **Drafting Service** — owns the generation pipeline (II.6). Orchestrates Claude calls; never talks to the UI directly except through the Orchestrator.
- **Guardrail + Provenance Service** — post-generation pass that (a) extracts factual claims, (b) attempts to resolve each to a citation, (c) flags fabricated/unsourced quotes, (d) marks the draft AI-assisted. Blocks the `→ Approved` transition while unresolved flags remain.
- **Review / Workflow Service** — the state machine (I.6). Single writer of Draft state. Emits an immutable audit event per transition.

## II.3 Key flow — News item → approved response

```mermaid
sequenceDiagram
    actor U as Analyst
    participant CP as Copilot
    participant O as Orchestrator
    participant R as Retrieval
    participant D as Drafting
    participant G as Guardrail
    participant W as Workflow

    U->>CP: "Draft a response" (Context: news item + chosen leader)
    CP->>O: action=draft, context, projection
    O->>R: voice(leader) + positioning(issue) + current(news)
    R-->>O: passages + metadata
    O->>D: brief + voice + projection
    D->>D: research→outline→draft (Claude)
    D->>G: candidate draft
    G->>G: claim extraction + citation resolve + quote check
    G-->>D: draft + citations + flags
    D->>W: create Draft v1 (state=Generated)
    W-->>U: draft with sourced claims + flags to review
    U->>W: edit / approve / reject (human-only)
    W->>W: append audit event
```

## II.4 Data model (core entities)

```
Leader        { id, name, role, voice_profile_id, active }
VoiceProfile  { id, leader_id, corpus_doc_ids[], style_features, last_built }
Issue         { id, title, summary, status, created }
Development    { id, issue_ids[], title, source_url, publisher, published_at, body }
Projection    { id, issue_id, leader_id, stance, tone, framing, humor_level }
Draft         { id, leader_id, issue_id, projection_id, type, parent_version_id,
                state, body, ai_assisted=true, created_by, created_at }
Citation      { id, draft_id, claim_span, source_type(corpus|news),
                source_ref, resolved(bool) }
ReviewEvent   { id, draft_id, from_state, to_state, actor, reason?, at }   // append-only
User          { id, name, role(analyst|reviewer|approver|admin) }
```

Invariants: a `Draft` cannot enter `Approved` while any `Citation.resolved = false` on a flagged factual claim (R-GR-1); `ReviewEvent` is never updated or deleted (R-GR-5).

## II.5 Context Object (the copilot's eyes)

Decide this schema before building UI — it is what makes "context-aware" concrete instead of per-screen special-casing (R-CP-2).

```json
{
  "screen": "leaders | news | issue | draft",
  "leader_id": "ldr_123",
  "issue_id": "iss_45 | null",
  "news_item_id": "dev_88 | null",
  "draft_id": "drf_9 | null",
  "selection": "user-highlighted text | null",
  "available_actions": ["redraft","shorten","reframe","change_tone","add_humor","cite_sources"],
  "projection_id": "prj_3 | null"
}
```

Every screen emits this; the copilot renders `available_actions` from it and passes it untouched to the Orchestrator. New screens = new `available_actions`, no orchestrator changes.

## II.6 Drafting pipeline

A speech is built in stages so each stage is inspectable and the guardrail pass has structured input:

1. **Research** — Retrieval pulls voice + positioning + current passages; for Issues, the deep-research brief (R-IS-2) is produced first as its own artifact.
2. **Outline** — Claude produces a structured outline from the brief + Projection. Cheap to review/redirect before full drafting.
3. **Draft** — Claude expands the approved outline in the leader's voice.
4. **Guardrail + cite** — claim extraction, citation resolution, fabricated-quote check; unresolved items become reviewer flags.
5. **Persist** — Draft v1 created in `Generated`; enters the state machine.

Model: Claude API for outline/draft/brief. Use a strong model for drafting (Opus-class) and a cheaper one for summarisation/extraction. Keep prompts that encode voice as *retrieved exemplars*, not hardcoded persona text, so voice stays grounded and auditable.

## II.7 Retrieval against Layer-0 (three modes)

The corpus is not one undifferentiated RAG blob. Split it:

- **Voice mode** — query the *target leader's own* corpus docs (Periyar/Anna/Kalaignar etc. for stylistic grounding when drafting in a lineage voice; the leader's own prior speeches for direct voice). Returns exemplar passages, not facts.
- **Positioning mode** — query manifestos + assembly/budget speeches for the org's stated stances on the Issue. Returns positions with citations.
- **Current mode** — query the News store for live developments. Returns dated, sourced items.

Each mode is a separate retriever with its own filters over the corpus `metadata.csv` fields (`category`, `sub_category`, `author`, `year`, `language`). This is exactly why the corpus build kept rich provenance metadata.

## II.8 Tech stack (mapped to your stack)

- **Frontend:** Next.js + TypeScript + Tailwind (existing). Side panel as a context-provider component holding the Context Object; Framer Motion for collapse/expand; persist panel state per route.
- **Backend:** Node/TS services behind the Orchestrator (or Python FastAPI for the drafting/retrieval services if you want to reuse the corpus tooling — the Layer-0 builder is already Python).
- **Vector DB:** pgvector (keeps corpus text + metadata + embeddings in one Postgres) or Qdrant if you need scale. pgvector is the lower-ops choice given corpus size.
- **Stores:** Postgres for metadata/drafts/audit (append-only table for `ReviewEvent`); object storage for raw corpus files.
- **LLM:** Claude API; streaming into the copilot panel.

## II.9 Security, roles, audit

- **RBAC:** `analyst` (research, draft, edit), `reviewer` (+ request changes), `approver` (+ approve/reject), `admin` (roles, sources, retention). Approve/reject gated to `approver` (I.6).
- **Audit:** append-only `ReviewEvent` + draft version chain = complete lineage, exportable (R-GR-5).
- **Data governance:** decide whether internal prior drafts feed voice profiles (I.10 Q4); keep public-corpus and internal material in separately-permissioned stores.
- **Isolation:** generation services never write Draft state directly — only the Workflow Service does, so the approval invariant can't be bypassed by a buggy generator.

## II.10 Build order (architecture cut)

1. Postgres schema + Workflow Service + audit (the invariant first).
2. Context Object + copilot shell + `summarize/redraft/tone` via Orchestrator.
3. Retrieval Service over the existing Layer-0 corpus (positioning + voice modes).
4. Drafting pipeline (outline → draft) + Guardrail/citation pass.
5. News ingestion + Projection + News workflow.
6. Issue deep-research briefs + tuning + analytics.

---

### Appendix — design decisions carried from review
- Human approval is a hard state transition, not an edit affordance (I.6).
- Provenance and no-fabricated-quotes are enforced in code at the guardrail gate, not left to policy (I.7).
- The copilot proposes; only people approve (R-CP-5) — the generator cannot write Draft state (II.9).
- The whole module is a consumer of Layer-0; retrieval is split three ways to match how the corpus was built (II.7).
