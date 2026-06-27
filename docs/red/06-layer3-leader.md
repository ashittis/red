# 06 — Layer 3: Leader Engine

**From strategy to a specific leader's voice.** Layer 2 says what an event means for
DMK; Layer 3 says **what a particular leader should actually say and do about it** — in
their own style, in Tamil, validated against doctrine.

## Business purpose
Generic talking points are useless. A statesmanlike line for M.K. Stalin is wrong for
the combative youth register of Udhayanidhi, or the literary, rights-focused voice of
Kanimozhi. Layer 3 gives **each leader a dedicated intelligence layer** that turns a
validated brief into a ready-to-use, leader-specific output bundle.

## Leader profiles (`backend/layer3_leader/profiles/`)
Four hand-authored profiles (JSON), each with `name`, `role`, `constituency`,
`communication_style` (tone, language mix, signature phrases, **avoids**),
`focus_areas`, `policy_areas` (closed vocab), `topics` (canonical), `approval_indicators`:

| Leader | Role (post-2026) | Voice |
|---|---|---|
| **M.K. Stalin** | Leader of the Opposition; DMK President | Statesmanlike, measured, invokes Kalaignar/Dravidian legacy |
| **Udhayanidhi Stalin** | Deputy Gen-Sec; MLA Chepauk | Youthful, direct, combative vs the TVK govt |
| **Kanimozhi** | Deputy Gen-Sec; MP Thoothukudi | Literary, bilingual, language & women's-rights focus |
| **Duraimurugan** | Gen-Sec; MLA Katpadi | Veteran, organisational, Cauvery/water & cadre |

Each profile encodes **what the leader avoids** (e.g. Stalin avoids personal attacks on
Vijay's film career; Udhayanidhi avoids caste-specific language) — the model obeys these.

## Brief → leader routing (`profiles.py`)
`route_brief_to_leaders()` scores each (brief, profile) pair by **closed-vocab overlap**
— shared `policy_areas` + shared `topics` + constituency match. Pairs above
`min_overlap` (default 1) are ranked and generated. So a federalism/water brief routes
to Duraimurugan; an education/NEET brief to Udhayanidhi; a language brief to Kanimozhi.

## Generation (`leader_engine.py`)
`generate_leader_brief(brief, profile)` → one **GPT-4o** call (fallback Gemini
2.5-flash; temp 0.4). The system prompt is a **DMK speechwriter writing in ONE leader's
voice**, post-2026 opposition posture, obeying the leader's style + avoids. It produces
the **output bundle**:

| Output | What it is |
|---|---|
| `positioning` | 1 English paragraph: the strategic recommendation for this leader |
| `speech_ta` | ~300-word **Tamil** speech draft in the leader's natural register |
| `speech_en_gloss` | English gloss of the speech (so non-Tamil reviewers can check it) |
| `talking_points` | **5** bilingual points, each `{ "ta": …, "en": … }` |
| `what_not_to_say` | **2** English cautions — the danger box |
| `policy_areas` | closed-vocab tags |

## Validate the speech through Layer 0
The drafted **speech** (the outward-facing public utterance) is passed to
`ideology_check(speech_text, topic_hint=primary_topic)`. Verdict sets status:
`validated` (aligned, no core violation) or **`flagged`** (errored / misaligned / core
violation) → human review before anyone speaks it.

## Output: `LeaderBrief`
Stored in `data/leaders/leader_briefs.db` (idempotent by `brief_id + leader_id`).
Carries the brief link, leader identity, inherited signal (salience, policy_areas,
constituency_tags, opposition_beneficiary), the full output bundle, the Layer 0
`ideology` verdict, `status`, and meta. A per-run manifest logs routed/generated/flagged
counts.

## In the UI
- **Leaders** page (`/leaders`) — roster cards (name, role, "N briefs · 30d").
- **Leader detail** (`/leaders/:id`) — profile header, all-time validated/flagged
  counts, a list of recent leader-briefs, and a **Speech Panel**: positioning, the Tamil
  speech + English gloss, talking points, and the red **"what NOT to say"** box.
- `POST /api/leaders/run` (batch) and `POST /api/leaders/run-one` (one brief → one
  leader, on demand for a strategist).

## Config (`layer3:` in settings.yaml)
generation `gpt-4o` (+ fallback), speech `target_words 300` / `n_talking_points 5` /
`n_what_not_to_say 2`, routing `min_overlap 1`, store `data/leaders/leader_briefs.db`.
