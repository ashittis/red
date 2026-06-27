# Layer 1 Feed Remediation & Volume Plan (follow-up track)

> Standalone plan, sequenced in **parallel** with Layer 2 — not a blocker for writing
> Layer 2 code, but a hard blocker for Layer 2's output meaning anything. Written
> 2026-06-23. Touches only Layer 1's own config (`backend/config/sources.yaml`) — no
> Layer 0 changes.

## Why this exists

Layer 2 (Narrative Engine) clusters Layer 1's `ready` articles into events and briefs on
them. Its quality is **structurally capped by Layer 1's coverage**:

- Today only **2 feeds work**: `the_hindu_tn` (English) and `hindu_tamil` (Tamil) — both
  under The Hindu's umbrella. Briefing off one publisher in two languages is not
  triangulation across outlets with different leanings.
- Only **~5 `ready` articles** exist in `ingested.db`. Clustering cannot be meaningfully
  validated on that — nearly every cluster is a singleton. Layer 2's clustering tests use
  synthetic fixtures precisely because the live data is too thin to exercise grouping.
- **No social signal** (Twitter/X, YouTube deferred) — so Layer 2's `opposition_risk` is a
  prediction from article text only, with no real reaction data until Layer 4.

## The disabled feeds (current state)

From `backend/config/sources.yaml`:

| id | lang | status | issue |
|---|---|---|---|
| `the_hindu_tn` | en | ✅ enabled | works (`.../tamil-nadu/feeder/default.rss`) |
| `hindu_tamil` | ta | ✅ enabled | works (`https://www.hindutamil.in/feed`) |
| `dinamani` | ta | ❌ disabled | feed serves malformed XML ("not well-formed invalid token") |
| `dinamalar` | ta | ❌ disabled | URL unverified |
| `nie_tn` | en | ❌ disabled | URL unverified |
| `vikatan` | ta | ❌ disabled | no stable public RSS confirmed |
| `murasoli` | ta | ❌ disabled | direct/feed access TBD |
| `twitter_x` | mixed | ⛔ deferred | needs paid X API tier (ToS) |
| `ktv_youtube` | ta | ⛔ deferred | needs YouTube Data API key/quota |

## Work items (priority order)

### 1. Add a clean, diverse Tamil source (quick win)
- Add **BBC Tamil** — `https://feeds.bbci.co.uk/tamil/rss.xml` (probed clean, ~24 entries,
  Tamil renders correctly). A non-Hindu-owned editorial voice immediately reduces the
  single-publisher bias. New `sources.yaml` entry, `category: tamil_media`, `enabled: true`.
- Optional second: **OneIndia Tamil** (`https://tamil.oneindia.com/rss/tamil-news-fb.xml`,
  ~30 entries, clean) for more volume.

### 2. Repair the malformed/unverified feeds
For each of `dinamani`, `dinamalar`, `nie_tn`, `vikatan`, `murasoli`:
- Find the current working RSS endpoint (publishers move these). For `dinamani`, the
  malformed-XML feed may need a section-specific URL or a tolerant parse; if no clean feed
  exists, leave disabled and note it — do NOT enable a feed that yields parse errors.
- `nie_tn` (New Indian Express TN) is the most valuable English add for cross-outlet
  triangulation — prioritize confirming its feed.
- Acceptance per feed: a fetch returns ≥10 real items, Tamil items render without mojibake
  (`python -c` fetch probe, eyeball the first title).

### 3. Accumulate real volume
- Run `run_ingestion.py --all` on a schedule (e.g. cron, every few hours) for **several
  days** so multiple outlets cover the same events and real clusters form.
- **Volume target before trusting Layer 2 clustering:** at least **~3–5 days** of multi-feed
  ingestion yielding **≥50 ready articles spanning ≥3 outlets**, with at least a few genuine
  multi-outlet events (the same story from ≥2 publishers within 72h).

### 4. Re-validate Layer 2 against real data
Once volume exists, this is the *actual* clustering verification (the synthetic-fixture tests
only proved the code path):
- `run_narrative.py` over the real corpus; inspect that multi-outlet stories collapse into one
  event (not N briefs), and that distinct same-week stories stay separate.
- Tune `layer2.cluster.window_hours` and `layer1.dedup.similarity_threshold` against observed
  behaviour.
- Have a Tamil reader spot-check a few `recommended_frame.ta` lines for fluency (the
  make-or-break Tamil-quality gate; heavier review lives in Layer 3).

## Also worth fixing alongside (noted, separate)
- **Layer 1 enrichment prompt** still calls DMK "the ruling party" — factually wrong post-2026
  (DMK is in opposition; TVK governs). Correct it to match Layer 2's framing.
- **Social ingestion (Layer 4 territory):** settle X API tier / YouTube Data API before
  enabling `twitter_x` / `ktv_youtube`.
- **Test-location drift:** Layer 1's tests live in `backend/layer1_ingestion/tests/`; the repo
  convention (and `pytest.ini testpaths=tests`) is `backend/tests/`. Relocate for
  auto-discovery.

## Done when
- ≥4 outlets enabled and verified (≥2 English, ≥2 Tamil, ≥1 non-Hindu-owned).
- Several days of real ingestion in `ingested.db` with genuine multi-outlet events.
- Layer 2 clustering re-validated on that real data and thresholds tuned.
