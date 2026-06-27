# 05 — Layer 2: Narrative Engine

**The event-to-strategy converter.** It answers the one question a strategist asks of
any development: *"What does this mean for DMK, and what should we say?"* Its output is
the **Brief** — the strategic core of RED.

## Business purpose
Raw news isn't strategy. Layer 2 reads the DMK-tagged articles from Layer 1, groups
related ones into a single **event**, and produces a **DMK-framed 3-part strategic
brief** — fast, consistent, and pre-checked against DMK doctrine. This is the work that
normally takes consultants days.

## Step 1 — cluster articles into Events (`cluster.py`)
`cluster_events(articles, window_hours=72, top_k=5)`:
- Two `ready` articles are **linked** if they share a Layer 1 `dedup_cluster_id`
  (same story) **or** share a `topic_tag`, **and** fall within **72 hours**.
- **Union-find** merges links into connected components — each component is one Event.
- Each Event carries: `primary_topic` (most frequent), the **top-5** most DMK-relevant
  members, and **aggregate signal** over *all* members (max salience, max relevance,
  unioned opposition_beneficiary / policy_areas / constituency_tags), plus the time
  window. Events are transient (never stored).

**Significance gate** (cheap, pre-LLM): an event qualifies if `agg_relevance ≥ 0.6`
(or, if `require_high_salience` is on, only `salience == high` events). Non-significant
events never reach the (expensive) generation model.

## Step 2 — generate the 3-part brief (`narrative.py` + `prompts.py`)
A single **GPT-4o** call (fallback Gemini 2.5-flash on quota; temp 0.3) over a context
block built from the event's top members. The system prompt is **permanently
DMK-framed** and encodes the post-2026 reality (DMK in opposition; TVK governs; reason
as a DMK strategist, never a neutral analyst).

The brief has exactly three parts:

| Part | What it is |
|---|---|
| **`significance`** | ~2 paragraphs: what happened and why it matters *to DMK as the opposition* — the real stakes, not a neutral summary |
| **`recommended_frame`** | `{ "ta": "<one crisp Tamil line DMK should say publicly>", "en": "<English gloss>" }` — natural political Tamil, the actual messaging |
| **`opposition_risk`** | ~1 paragraph: how adversaries respond — the **governing TVK administration** explicitly, plus AIADMK and BJP |

Plus `policy_areas` coerced to the closed vocab.

## Step 3 — validate the frame through Layer 0
The brief's `recommended_frame` (its *own invented* outward claim) is passed to
`ideology_check(frame_en, topic_hint=primary_topic)`. The verdict sets the brief's
**status**:
- **`validated`** — verdict `aligned` and no `core_position_violated`.
- **`flagged`** — errored, `misaligned`, or a **core** DMK position violated → routed
  to human review, **not** auto-published.

This is the key quality gate: Layer 2 checks the line *it itself wrote*, so a brief can
never quietly recommend something off-doctrine.

## Output: `NarrativeBrief`
Stored in `data/narratives/narratives.db` (table `briefs`, idempotent by id derived
from topic + article_ids). Carries identity/provenance (topics, article_ids,
source_names, n_articles, window), aggregate signal (salience, agg_relevance,
opposition_beneficiary, policy_areas, constituency_tags), the three brief parts, the
Layer 0 `ideology` verdict, `status`, and meta (generation_model, ideology_version,
created_at). A per-run manifest logs counts (events, gated_out, generated, flagged,
failed).

## In the UI
The **Briefs** page (`/briefs`) shows briefs in two columns — **Needs Review**
(flagged) vs **Validated** — with a "High salience" filter and a detail modal (full
significance, the ideology verdict + confidence, source articles, frame). A "Run briefs"
button triggers `POST /api/briefs/run`. The **Dashboard** headline — *"X% of briefs
validated against DMK ideology"* — comes straight from these statuses.

## Config (`layer2:` in settings.yaml)
generation `gpt-4o` (+ `gemini-2.5-flash` fallback), cluster window 72h / top_k 5,
significance `min_relevance 0.6`, store path `data/narratives/narratives.db`.
