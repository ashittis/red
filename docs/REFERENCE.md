# RED — Documentation Reference

> Consolidated reference for everything in `docs/`. Generated 2026-06-22.

## Files in this folder

| File | Type | Contents |
|---|---|---|
| `idea.md` | Markdown | Vision & concept — what RED is, the four engines, value prop |
| `roadmap.md` | Markdown | DMK-specific architecture & 21-day build plan |
| `red_dmk_corrected_architecture.png` | Image | Layered architecture diagram (Layer 0–4) — see text version in `roadmap.md` |
| `RED_Agentic_OS_for_Political_Strategy.pptx` | PowerPoint | Pitch deck (binary — not summarized here) |

---

## What RED Is

RED is an **agentic AI platform for political parties and strategy firms** — a decision, narrative, leadership, and campaign *operating layer*, not a content generator or campaign automation tool. It augments the strategist (field intelligence, judgment, relationships, context) rather than replacing them.

**One-line pitch:** an agentic political operating system — ideology, leadership, narrative, and campaign agents working together to convert political information into coordinated strategic action.

---

## The Concept: Four Engines (from `idea.md`)

1. **Ideology Engine — the Party Brain.** Trained on the party's historical corpus (ideology, speeches, manifestos, debates). Ensures every recommendation is ideologically consistent. Acts as permanent institutional memory.
2. **Leader Engine — per MLA/MP.** Dedicated intelligence layer per leader: tracks sentiment, media perception, constituency feedback, past speeches → produces positioning recommendations and speech generation.
3. **Campaign Engine — content intelligence & narrative simulation.** Houses two adversarial agent groups:
   - **Persona Agents** — simulate voter personas (student, neutral, supporter, skeptic) to test narratives.
   - **Counter Agents** — adversarial agents simulating criticism/opposition.
   - Flow: *Idea → Content → Counter Reaction → Persona Response → Refined Narrative → Campaign Recommendation*.
4. **Political Narrative Engine — event-to-strategy converter.** Monitors bills, policies, events, media → answers "What does this mean politically for us?" (opportunity/risk/voter reaction/positioning).

**Coordinated output bundle:** policy brief + speech + campaign direction + talking points + public positioning — in minutes.

---

## The Architecture: DMK Implementation (from `roadmap.md`)

The roadmap reframes the four engines as a **priority stack** where the Ideology Engine is the always-on foundation (Layer 0), loaded before anything else so all data is interpreted through DMK's lens.

```
Layer 0 — Ideology Engine (always-on, loaded at startup)
Layer 1 — Ingestion Engine (raw world → ideology-filtered context)
Layer 2 — Narrative Engine (interprets events through DMK's frame)
Layer 3 — Leader Engine (strategy → specific MLAs/MPs)
Layer 4 — Social Intelligence (Tamil Nadu voter pulse)
```

### DMK-specific constraints
- **75+ years of documented ideology** (Periyar, Anna, Kalaignar, MK Stalin 2021–) — the trainable competitive moat.
- **Bilingual, Tamil-primary.** English-only processing is useless. Hard technical requirement.
- **Constituency-level granularity** — DMK's strength is hyperlocal; Leader Engine needs real constituency data.

### Module summaries
- **Module 0 — Ideology Engine:** Collect DMK corpus (manifestos 1949–2024, Kalaignar speeches/novels, Stalin CM speeches, resolutions). Ingest with Gemini 1.5 Pro (1M context) → structured JSON position statements → ChromaDB with Tamil + English embeddings (`text-embedding-3-small` for EN, `multilingual-e5-large` for Tamil). `ideology_check()` runs on every output.
- **Module 1 — Ingestion Engine:** Tamil sources (Dinamani, Dinamalar, Vikatan, Hindu Tamil, Murasoli, Kalaignar TV, Assembly proceedings) + English (Hindu, TNIE, ToI, Wire, Scroll) + social. DMK-aware enrichment pass tags policy area, opportunity/risk, benefiting opposition, relevant leader, affected constituencies.
- **Module 2 — Narrative Engine:** Permanently DMK-framed system prompt. Produces 3-part brief: political significance, recommended frame, opposition risk assessment.
- **Module 3 — Leader Engine:** JSON leader profiles (style, language mix, signature phrases, portfolio, constituency issues, approval). Build 10–15 key leaders first (Stalin, Udhayanidhi, active ministers). Output: positioning rec + Tamil speech draft + bilingual talking points + "what not to say".
- **Module 4 — Social Intelligence:** Monitor Twitter/X, YouTube comments, Facebook, Telegram, r/tamilnadu. Two-pass Tamil sentiment (Gemini translates → GPT-4o classifies), 1-hour delay. Surfaces emerging-narrative tracker (volume spikes, sentiment, opposition narratives, recommended response).

### Tech stack referenced
- **Models:** Gemini 1.5 Pro (ingestion/translation), GPT-4o (enrichment/classification/generation).
- **Vector store:** ChromaDB (Tamil + English embeddings).
- **DB:** Postgres (raw + enriched articles).
- **Scraping:** snscrape (Twitter/X).
- **Frontend:** Dark "war-room" UI, four panels (live feed, engine stream, social pulse, output bundle), WebSocket live updates.

### 21-day build plan (phases)
1. **Days 1–5:** Ideology corpus + ChromaDB + validation API.
2. **Days 6–9:** Ingestion fetcher + DMK enrichment layer.
3. **Days 10–11:** Narrative Engine (brief generation, WebSocket streaming).
4. **Days 12–15:** Leader profiles + Leader Engine (Tamil speech, ideology-checked).
5. **Days 16–17:** Social intelligence (scraping, Tamil sentiment, spike detection).
6. **Days 18–21:** Frontend, pre-loaded demo scenarios (NEET exemption, Cauvery dispute, BJP attacks on Dravidian model), end-to-end test + Tamil quality review.

### The make-or-break factor
**Tamil language quality.** If speech output reads like machine-translated English, the product is dead with any DMK strategist. Validate with a Tamil-fluent political reviewer; if low, generate EN → human-translate → use as few-shot examples.

---

## idea.md vs roadmap.md — how they relate

- `idea.md` = **generic product vision** (party-agnostic, four engines including Campaign Engine with Persona/Counter agents).
- `roadmap.md` = **concrete DMK build** that restructures engines into a 5-layer stack (Ideology as foundation, adds dedicated Ingestion + Social Intelligence layers). The Campaign Engine's Persona/Counter agents from `idea.md` are not yet detailed in the roadmap's layer stack.
