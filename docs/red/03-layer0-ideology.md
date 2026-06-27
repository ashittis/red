# 03 — Layer 0: Ideology Engine

**The moat.** An always-on service that checks any proposed political communication
against DMK's documented 75-year ideology and returns an **alignment verdict**. Every
other layer calls it before trusting an outward-facing output.

## Business purpose
Make sure **nothing RED produces contradicts DMK's identity**. It answers: *"Is this
statement consistent with what DMK has always stood for — and if not, which specific
documented position does it violate?"* It is the institutional memory that compounds.

## The atomic unit: `PositionStatement`
Every piece of the corpus is one extracted DMK political position
(`backend/layer0_ideology/schema.py`):

| Field | Meaning |
|---|---|
| `id` | deterministic hash of (source + topic + position) → idempotent |
| `topic` | normalized canonical topic id |
| `position` | the stance, **paraphrased in English** (never long verbatim) |
| `position_original_language` | short Tamil fragment if politically significant |
| `strength` | `core` / `stated` / `implied` — how binding (drives validation severity) |
| `policy_areas` | from the closed `POLICY_AREAS` vocab |
| `source_type` | manifesto / speech / policy_doc / foundational_ideology / literature / … |
| `source_title`, `source_excerpt`, `source_language` | provenance (short, paraphrased) |
| `source_confidence`, `source_authority` | 0–1 trust weights by tier |
| `speaker`, `year`, `constituency_relevance` | attribution + locality |
| `ideology_version`, `superseded_by`, `active` | versioning / lifecycle |

## How `ideology_check()` works
`ideology_check(proposed_text, topic_hint=None)`:
1. Embed the text with **both** the OpenAI English embedder and the local Tamil e5
   embedder.
2. Query **both** ChromaDB collections (`positions_en`, `positions_multi`), merge &
   dedupe by id, keep the top-5 nearest positions. (Querying both means a Tamil-sourced
   position can surface even for English input.)
3. Send those retrieved positions + the proposed text to the **GPT-4o judge** (with a
   Gemini fallback if OpenAI quota is exhausted).
4. Return a verdict dict:
   ```json
   {
     "verdict": "aligned | partially_aligned | misaligned",
     "confidence": 0.0-1.0,
     "conflicting_position_id": "pos_… | null",
     "explanation": "names the contradicted position if misaligned",
     "core_position_violated": true|false,
     "retrieved_positions": [ … ],
     "latency_seconds": 1.2,
     "judge_model": "gpt-4o"
   }
   ```
If nothing relevant is retrieved, it returns a **low-confidence "aligned"** with an
honest "corpus may not cover this yet" — it never fabricates a verdict.

**Resilience:** if the English embedder fails (e.g. OpenAI down), retrieval falls back
to the local e5 multilingual collection only — the check degrades gracefully instead of
failing.

## The corpus today
**11,913 embedded positions** across a tiered, authority-weighted source base:

| Tier | Authority | Sources ingested | Positions |
|---|---|---|---|
| **A** Core doctrine | 1.0 | 4 manifestos (2021/24/26, EN+TA), Governor's Address ×3, 7 dept policy notes | ~7,350 |
| **B** Leadership/practice | 0.8 | 3 TN budget speeches | ~1,936 |
| **C** Foundational philosophy | 0.6 | Periyar Collected Works, Anna's books, Kalaignar (Nenjukku Needhi, Kuraloviyam) | ~2,625 |
| **D** Literary/contextual | 0.3 | (folded into C — Kalaignar literary works) | — |

Two extraction modes by source type:
- **Policy docs** (manifestos, speeches) → dense, per-position extraction; `core`
  reserved for foundational pillars only.
- **Books / founders' writings** → **sparse thematic** extraction (themes only, never
  `core`, low authority) so a 400-page novel doesn't flood the corpus.

See [09 — Operations](09-operations-and-status.md) and `backend/data/corpus/REPORT.md`
for the full source inventory + the `missing_sources.csv` of items that couldn't be
legally/publicly obtained.

## How the corpus was built (the pipeline)
```
acquire (download / Gemini-OCR / archive.org harvest)
  → prepare_drops.py  (folder→type, Tamil auto-OCR, metadata)
  → run_corpus.py     (chunked thematic/dense extraction → embed into ChromaDB)
```
Hardened with timeout + retry + JSON-salvage; a **skip-extraction fast path** re-embeds
existing extractions instantly on recovery; everything idempotent by deterministic id.

## Quality gate (Phase 0 exit)
A **20-statement acceptance test** (`backend/tests/test_ideology_check.py`) — 10
statements that should be `aligned`, 10 that should be `misaligned`, grounded in the
real corpus. **Currently 20/20 passing.** This is the formal sign-off that downstream
layers can safely build on Layer 0.

## Why it's the foundation
Because every layer above calls `ideology_check()`, the corpus growing only *improves*
quality — it never changes the interface. That's what let Layers 1–4 be built in
parallel against a frozen contract.
