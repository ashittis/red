# 07 — Layer 4: Social Intelligence

**What Tamil Nadu voters are actually saying** — and which conversations are spiking
that no brief covers yet. This is the real-time voter-pulse layer.

> ⚠️ **Current status:** the **fetch → store** spine is built and live. The
> **sentiment analysis** and **spike detection** stages are **deferred stubs** (no-op)
> — their full logic is written and configured but not yet executing (originally
> blocked on OpenAI quota). So today Layer 4 collects posts but does not yet produce
> sentiment snapshots or emerging-narrative spikes. The UI shows this honestly
> ("No snapshots yet").

## Business purpose
No human team can read the volume of Tamil political social chatter. Layer 4 is designed
to surface, in near-real-time: **how voters feel** about each topic, **which way DMK
should read it** (opportunity/risk), and — most actionably — **topics spiking in volume
that Layer 2 hasn't briefed**, i.e. "voters are talking about something we have no line
on yet."

## Sources (`backend/config/sources.yaml`, `sources.py`, `fetchers/`)
| Source | Platform | Auth | Cost model |
|---|---|---|---|
| `ktv_youtube` — Kalaignar TV | YouTube Data API v3 | `YOUTUBE_API_KEY` | free quota (~10k units/day) |
| `twitter_x` — DMK/Stalin/TVK/AIADMK queries | X official API | `X_BEARER_TOKEN` | **pay-per-read (~$0.005)** — hard ceiling |
| `reddit_tamilnadu` — r/tamilnadu | Reddit (PRAW, read-only) | client id/secret | free/cheap |

Each fetcher pulls posts **and** comments, normalizes to a `SocialPost` (deterministic
id, source, raw_text, language, posted_at, author_handle, engagement_count), with
per-item error isolation.

**X cost circuit-breaker** (`x_fetcher.py`): a `within_budget()` check against an
`x_read_counter` table keyed by billing month (`YYYY-MM`). It re-checks **after every
page** and halts mid-run if `layer4.x.monthly_read_ceiling` (default 5000 ≈ $25/mo) is
hit. Fail-safe: ceiling ≤ 0 → fetch nothing.

## The pipeline (`pipeline.py`)
`fetch → store → [sentiment: deferred] → [spike: deferred]`

1. **Fetch** (`_gather`) — enabled sources, per-source isolation → `list[SocialPost]`.
2. **Store** (`_process`) — idempotent upsert into `data/social/social.db` table
   `social_posts`. Manifest logs fetched/stored/skipped/failed.
3. **Sentiment** (`_sentiment_stage` → `sentiment.py`) — **DEFERRED STUB.**
4. **Spike** (`_spike_stage` → `spike.py`) — **DEFERRED STUB.**

## Designed sentiment logic (when enabled) — two-pass Tamil
- **Pass 1 — translate:** batch non-English posts → English via **Gemini 2.5-flash**
  (cheap, deterministic). Failure → use raw text.
- **Pass 2 — classify:** batch via **GPT-4o** (fallback Gemini). Per post →
  `sentiment` (`positive/negative/neutral/mixed`), canonical `topics` (via
  `normalize_topic`), an ≤8-word paraphrased `theme` (never a verbatim quote), and
  `dmk_stance` (`opportunity/neutral/risk` — Layer 1's exact vocab).
- **Aggregate** posts by topic over a 24h window into a **`SentimentSnapshot`**:
  `sentiment_distribution` (counts), modal `dmk_stance`, top dominant themes, sample
  post ids.

## Designed spike logic (when enabled) — rolling baseline
`run_spike()` compares last-24h volume per topic against a trailing **7-day** baseline.
If `current > baseline_per_day × 2.5` (and ≥ 3 posts), it emits an **`EmergingNarrative`**.
Crucially, it **cross-references Layer 2 briefs**: if no validated brief covers that
topic, `related_brief_id = null` — **the actionable signal**: "this is spiking and we
have no line on it."

## Storage
`data/social/social.db` (WAL): tables `social_posts`, `sentiment_snapshots`,
`emerging_narratives`, `x_read_counter`. All ids deterministic (idempotent). A
`get_social_context(topic)` helper is the contract for feeding social signal back into
Layers 2/3 (deferred until sentiment/spike run).

## In the UI
**Social Pulse** page (`/social`) reads `/api/social/snapshots` + `/api/social/narratives`
and renders an **honest three-state** view:
- **`empty`** (current) — "Layer 4 is live but no sentiment snapshots yet. Add
  social-source credentials and run a social pass to populate this view."
- **`ready`** — KPI cards (topics tracked, posts analyzed, emerging spikes, uncovered
  spikes), an emerging-narratives table (with Uncovered/Briefed badges), and
  per-topic sentiment-snapshot cards (stacked sentiment bar + dmk_stance badge +
  dominant themes).
- **`not_built`** — should not happen once tables exist.

It **never fabricates** sentiment numbers — an empty layer reads as empty.

## Config (`layer4:` in settings.yaml)
fetch limits per platform; `x.monthly_read_ceiling 5000`; sentiment
`translate gemini-2.5-flash` / `classify gpt-4o`, `window_hours 24`; spike
`baseline_window_days 7` / `volume_multiplier 2.5`; store `data/social/social.db`.
