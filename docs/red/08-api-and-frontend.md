# 08 — API & War-Room UI

The backend exposes the layers over **FastAPI**; the **React war-room dashboard** is
how a strategist actually uses RED.

## API — auth & safety
- **Bearer-token auth** (`backend/api/auth.py`): every route except `/health` requires
  `Authorization: Bearer <token>`, matched against `API_AUTH_TOKEN` in `backend/.env`.
  Missing/wrong token → **401**; missing server config → 500 (loud-fail, never
  allow-all).
- **Run lock** (`run_lock.py`): a per-layer `threading.Lock`. Only one pipeline run per
  layer at a time; a second concurrent `/run` → **409 Conflict**.
- **Per-request DB connections** (`deps.py`): a generator dependency per layer that
  connects, `init_db()`s, yields, and closes. Connections use
  **`check_same_thread=False` + WAL + busy_timeout** so FastAPI's threadpool can close a
  connection on a different thread and concurrent dashboard requests don't collide.
  *(This was a real bug — concurrent panel loads 500'd until this fix.)*
- **CORS** allows the Vite dev origin (`:5173`); in dev, Vite proxies `/api` → `:8000`.
- `GET /health` → `{"status":"ok"}` (open, for liveness).

## API — routes
| Router | Method + path | Purpose |
|---|---|---|
| **Briefs** (L2) | `GET /api/briefs` | list briefs; filter `status` / `topic` / `limit` |
| | `GET /api/briefs/{id}` | one brief (404 if absent) |
| | `POST /api/briefs/run` | trigger Layer 2 pipeline (guarded) |
| **Leaders** (L3) | `GET /api/leaders` | roster + 30-day brief counts |
| | `GET /api/leaders/{id}` | profile + stats + recent leader-briefs |
| | `GET /api/leaders/{id}/briefs/{leader_brief_id}` | one leader-brief (speech bundle) |
| | `POST /api/leaders/run` | trigger Layer 3 batch (guarded) |
| | `POST /api/leaders/run-one` | route one brief → one leader on demand |
| **Ingestion** (L1) | `GET /api/ingestion/items` | ready articles (id, title, source, published, relevance) |
| **Social** (L4) | `GET /api/social/snapshots` | `{layer4_status, snapshots[]}` |
| | `GET /api/social/narratives` | emerging narratives |
| | `POST /api/social/run` | trigger Layer 4 (guarded) |
| **Pipeline runs** | `GET /api/pipeline-runs` | per-layer last-run summary (from manifests) |

`/run` endpoints wrap each layer's `pipeline.run()`. Read endpoints serialize the
layer's stored records via their `to_dict()`.

## Frontend — stack & auth
- **React 18 + TypeScript + Vite 5 + Tailwind 4**, Recharts (charts), Radix UI
  (primitives), Lucide (icons), react-router 6.
- **Token gate** (`TokenGate.tsx`): paste the shared bearer token → validated against
  `GET /api/briefs?limit=1` → stored in `localStorage` (`red_api_token`). Any 401
  later fires a `red-unauthorized` event → token cleared → back to the gate.
- **`api/client.ts`** attaches the token to every request; **`useApi<T>(path)`** is the
  fetch-with-state hook (data/loading/error/reload) used by every page.

## Frontend — pages (the war-room)
| Nav | Route | Shows | Calls |
|---|---|---|---|
| **Dashboard** | `/dashboard` | "% briefs validated" hero, KPI cards, briefs-per-day bar + status pie, recent briefs; "Run briefs" | `/api/briefs`, `/api/leaders`, `/api/pipeline-runs` |
| **Briefs** | `/briefs` | two columns Needs-Review vs Validated, high-salience filter, detail modal | `/api/briefs` |
| **Leaders** | `/leaders` | roster cards | `/api/leaders` |
| **Leader detail** | `/leaders/:id` | profile, validated/flagged counts, recent briefs, **Speech Panel** (positioning, Tamil speech + gloss, talking points, "what NOT to say") | `/api/leaders/{id}` (+ brief) |
| **Live Feed** | `/live` | ingested articles table (title, source, published, relevance %) | `/api/ingestion/items` |
| **Pipeline Runs** | `/runs` | 4 layer cards: item count, last run, ok/never-run | `/api/pipeline-runs` |
| **Social Pulse** | `/social` | sentiment snapshots + emerging narratives, or honest empty state | `/api/social/snapshots` + `/narratives` |
| **Settings** | `/settings` | masked token, dark-mode toggle, sign-out | — |

## Design principles in the UI
- **Honest states.** Loading → skeletons; empty → page-specific "nothing yet + how to
  populate it"; Layer 4 distinguishes `empty` (built, no data) from `not_built`. It
  **never shows placeholder/fake numbers**.
- **Status is first-class.** Briefs and leader-briefs surface `validated` vs
  `flagged (needs review)` everywhere, because human review of flagged outputs is part
  of the workflow, not an edge case.
- **Single-team tool.** One token, one process; concurrency guards + a thin, intentional
  surface rather than multi-tenant complexity.
