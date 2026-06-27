# PHASE 0 BUILD PLAN — Ideology Engine (RED Layer 0)

**How to use this document with Claude Code:**
Don't paste the whole thing and say "build this." Work through it **step by
step**. At the start of each session, tell Claude Code which Step number
you're on and paste just that step's instructions. After each step, run the
"Verify" command yourself before moving to the next step. If Claude Code
tries to jump ahead (e.g. start writing the embedding code while you're
still on Step 2), stop it and redirect it back to the current step.

This is deliberate: Layer 0 is your moat. If the foundation is wrong,
everything built on top of it inherits the error. Slow and checked beats
fast and broken here.

---

## Before Step 1: environment setup

Tell Claude Code:

> Set up a Python project for "ideology_engine" with a virtual environment.
> Python 3.11+. I'll be using ChromaDB, sentence-transformers, the Google
> Gemini SDK, and the OpenAI SDK. Create the venv, a requirements.txt, and
> confirm `python3 --version` and `pip --version` both work in the activated
> venv before doing anything else.

**You do this yourself (not Claude Code):**
1. Get a Gemini API key (Google AI Studio) and an OpenAI API key.
2. Store them as environment variables, never in code:
   ```bash
   export GEMINI_API_KEY="..."
   export OPENAI_API_KEY="..."
   ```
   Or put them in a `.env` file that's in `.gitignore` from the very first
   commit — tell Claude Code to set up `.gitignore` before any other file.
3. Confirm current model names yourself before locking them in. Things to
   check in your provider's docs right now, because model lineups shift
   every few months and this document will go stale:
   - Is `gemini-3.1-pro` (or whatever Gemini's current largest-context model
     is) still active, not deprecated?
   - Is `gpt-4o` still the right OpenAI pick for reasoning quality vs. cost,
     or has something newer superseded it?
   - These two answers go into `config/settings.yaml` in Step 1 — get them
     right before that file is written, because every later step reads from it.

**Verify before continuing:** venv activates, `pip list` shows nothing
broken, both API keys work with a one-line test call (ask Claude Code to
write a 5-line smoke-test script that just confirms each key authenticates).

---

## Step 1 — Project skeleton + config

**Goal:** directory structure exists, one config file is the single source
of truth for every model name and path used later.

**Tell Claude Code:**

> Create this exact directory structure under `ideology_engine/`:
> ```
> ideology_engine/
> ├── config/
> ├── data/
> │   ├── raw/
> │   │   ├── manifestos/
> │   │   ├── speeches/
> │   │   ├── resolutions/
> │   │   └── policy_docs/
> │   ├── extracted/
> │   └── manifest/
> ├── src/
> ├── scripts/
> ├── tests/
> └── chroma_db/
> ```
> Then create `config/settings.yaml` with these sections: `extraction`
> (model name, fallback model, temperature), `validation` (model name,
> temperature, max_retrieved_positions), `embeddings` (separate English
> and multilingual sub-sections — English uses an OpenAI embedding model,
> multilingual uses `intfloat/multilingual-e5-large-instruct` run locally
> via sentence-transformers), `vector_store` (chromadb persist path,
> two collection names — one English, one multilingual), and
> `corpus_priority` (a tiered list: tier_1 = 2024 manifesto + 2021
> manifesto + Stalin CM speeches 2021-present; tier_2 = party resolutions
> + policy position papers; tier_3 = Kalaignar speeches + founding
> documents; tier_4 = Kalaignar literary works).
>
> Use whatever current model names I confirmed are active right now —
> I'll give you those names. Add a comment at the top of the file noting
> today's date and that model names need re-verification if this file is
> read more than ~3 months later.
>
> Also create `.gitignore` excluding `chroma_db/`, `__pycache__/`, `.env*`,
> and any API key files.

**Why this order:** nothing else can be written correctly until paths and
model names are nailed down in one place. If you let Claude Code hardcode
a model name into multiple files now, you'll be fixing it in five places
later instead of one.

**Verify before continuing:**
- [ ] Directory tree matches exactly
- [ ] `settings.yaml` parses with `python3 -c "import yaml; yaml.safe_load(open('config/settings.yaml'))"`
- [ ] No API keys appear anywhere in any committed file
- [ ] `git status` shows `chroma_db/` and `.env` are ignored

---

## Step 2 — The data schema (`src/schema.py`)

**This is the most important file in the entire project.** Get this wrong
and you re-extract and re-embed the whole corpus later.

**Tell Claude Code:**

> Create `src/schema.py` defining a `PositionStatement` dataclass — the
> atomic unit representing one extracted DMK political position. It needs:
>
> - `id`: a deterministic hash (not random) generated from source title +
>   topic + position text, so re-running extraction on an unchanged
>   document produces the same IDs instead of duplicating rows.
> - `topic`, `position` (the position itself, paraphrased in English —
>   never a long verbatim quote from the source)
> - `position_original_language`: optional short Tamil fragment if it
>   captures something distinctively
> - `source_type`: enum — manifesto / speech / resolution / policy_doc /
>   assembly_record / literary_work
> - `source_title`, `source_excerpt` (capped short, paraphrased — this
>   will contain copyrighted material, so never store long verbatim
>   passages here), `source_page_or_section`, `source_language` (ta/en/mixed)
> - `speaker` (nullable — null means institutional/party position not
>   attributed to one person), `year`, optional precise `date`
> - `strength`: enum — core / stated / implied. This is the field that
>   lets downstream validation distinguish "this contradicts our founding
>   charter" from "this is a minor tonal mismatch." Core should be treated
>   as near-immutable by anything that reads this later.
> - `superseded_by`: optional id of a newer PositionStatement, for when a
>   position is formally revised rather than just contradicted
> - `active`: bool, false if formally retracted
> - `policy_areas`: list from a FIXED closed vocabulary (not free text) —
>   federalism, language_policy, social_justice, caste, religion,
>   economic_policy, womens_rights, education, healthcare, agriculture,
>   industry_labour, environment, law_order, centre_state_relations.
>   Define this vocabulary as a module-level constant `POLICY_AREAS` list.
> - `constituency_relevance`: list of constituency names if mentioned
> - Methods: `to_embedding_text()` (returns "topic: position" — combining
>   both gives embedding models more surface area to match against than
>   position text alone), `to_metadata_dict()` and `from_metadata_dict()`
>   for round-tripping through ChromaDB metadata (which only accepts flat
>   str/int/float/bool — so list fields need JSON-stringifying on the way
>   in and parsing on the way out).
>
> Write a quick inline test (or a tests/test_schema.py) that constructs
> one PositionStatement, converts it to a metadata dict, converts it back,
> and asserts the round trip preserves topic, policy_areas, and strength
> exactly.

**Why `strength` and the closed `policy_areas` vocabulary matter:** without
strength, every contradiction looks equally serious to the validation
function later — you can't tell "block this" from "flag this for review."
Without a closed vocabulary, Layer 1's enrichment tags (built later) and
Layer 0's position tags will drift apart and stop matching each other at
query time.

**Verify before continuing:**
- [ ] Schema file has no import errors: `python3 -c "from src.schema import PositionStatement"`
- [ ] Round-trip test passes
- [ ] You've personally read every field and agree with what it captures —
      changing this later is expensive

---

## Step 3 — Model client wrappers (`src/llm_clients.py`)

**Goal:** isolate every external API call into one file so swapping a
model later (they get deprecated — see the date-stamped note in Step 1)
is a one-file change, not a search-and-replace across the codebase.

**Tell Claude Code:**

> Create `src/llm_clients.py` with three functions, all reading model
> names from `config/settings.yaml` (never hardcoded inline):
>
> 1. `extract_positions_from_document(document_text, source_title,
>    source_type, model=None)` — sends the full document text to the
>    extraction model with a system prompt instructing it to extract
>    atomic political position statements as a JSON array. Each array
>    element should have: topic, position (paraphrased, English),
>    position_original_language (nullable), source_excerpt (paraphrased,
>    under 15 words), speaker (nullable), year (nullable), policy_areas
>    (must come from the fixed vocabulary list — restate that list
>    explicitly in the prompt), strength (core/stated/implied). The
>    prompt must explicitly instruct: do not copy long verbatim sentences,
>    paraphrase everything except short quoted fragments under 10 words
>    where exact wording is politically significant (e.g. a specific
>    pledge). Parse the response as JSON and raise a clear error if it
>    isn't valid JSON or isn't a list.
>
> 2. `judge_alignment(proposed_text, retrieved_positions, model=None)` —
>    sends a system prompt establishing the model as "an expert on DMK's
>    75-year ideology and political history," then a user prompt with the
>    retrieved historical positions (as JSON) and the proposed text, asking
>    for a JSON verdict object: verdict (aligned/partially_aligned/
>    misaligned), confidence (0-1), conflicting_position_id (nullable),
>    explanation (1-2 sentences, must name the specific contradicted
>    position if misaligned), core_position_violated (bool — true only if
>    a "core" strength position is contradicted). Tell the model explicitly:
>    if nothing retrieved is actually relevant, say so honestly and default
>    to aligned rather than forcing a judgment against irrelevant context.
>
> 3. `embed_english(texts: list[str]) -> list[list[float]]` using the
>    OpenAI embeddings API and whatever model is configured.
>
> 4. `embed_multilingual(texts: list[str], is_query: bool) -> list[list[float]]`
>    using sentence-transformers and `intfloat/multilingual-e5-large-instruct`,
>    loaded once as a lazy singleton (it's a large model, don't reload it
>    per call). CRITICAL: E5 models require a literal "query: " prefix on
>    text when it's a search query, and "passage: " prefix when it's a
>    corpus document being indexed — this is a training-time convention,
>    not optional, and skipping it silently degrades retrieval quality
>    without raising any error. Implement this prefixing inside the
>    function based on the `is_query` flag so callers can't forget it.

**Verify before continuing:**
- [ ] Each function has a docstring explaining what it does and why
- [ ] Write a tiny manual smoke-test script calling each function once
      with trivial input (e.g. embed a single short sentence, extract from
      a 3-sentence fake document) — confirm each one actually returns
      something sensible before moving on. **Do this with real API keys,
      not mocks.** A mocked test here gives you false confidence; you need
      to know the actual SDK calls work against the actual APIs.
- [ ] Confirm the E5 prefix logic specifically: embed the same sentence
      once with `is_query=True` and once with `is_query=False` and print
      both vectors' first few values — they should differ (different
      prefix text means different embedding input).

---

## Step 4 — Extraction pipeline (`src/extract.py` + `scripts/run_extraction.py`)

**Goal:** turn one raw text file into validated `PositionStatement` objects
saved as JSON, with lineage tracked in a manifest.

**Tell Claude Code:**

> Create `src/extract.py` with:
> - `extract_document(file_path, source_title, source_type,
>   source_language, model=None)` — reads the file, calls
>   `extract_positions_from_document`, then for each raw JSON element:
>   validates required fields exist and aren't empty, coerces
>   `policy_areas` against the fixed vocabulary (drop and log-warn any
>   tag the model invented that isn't in the list — don't crash the whole
>   batch over one bad tag), constructs a `PositionStatement` with a
>   deterministic id, and collects valid ones into a list. Skip and log
>   malformed entries individually rather than failing the whole document.
> - `save_extracted(statements, output_path)` — writes the list as JSON
>   (via `to_metadata_dict()` on each) to `data/extracted/`.
> - `update_manifest(manifest_path, source_file, output_file,
>   source_title, n_positions)` — maintains a flat JSON file at
>   `data/manifest/manifest.json` mapping each raw source file to: a hash
>   of its content (so you can detect if the source changed and needs
>   re-extraction), where its extracted output went, how many positions
>   came out, when, and an `embedded: false` flag that Step 5 flips to true.
>
> Then create `scripts/run_extraction.py` as a CLI:
> `python scripts/run_extraction.py --file <path> --title "..." --type
> manifesto --language en` for one file, or `--dir <path>` to batch-process
> every .txt/.md file in a directory (deriving title from filename). On
> directory mode, catch and log errors per-file rather than letting one
> bad file kill the whole batch.

**Verify before continuing — this is a real checkpoint, not a formality:**
1. Get the actual text of the 2024 DMK manifesto (or even just its first
   2-3 pages to start small) into `data/raw/manifestos/`.
2. Run extraction on it for real.
3. **Open the resulting JSON file and read it yourself.** Check:
   - [ ] Are the extracted positions actually accurate to what the
         manifesto says? (Not hallucinated, not garbled)
   - [ ] Is the paraphrasing genuine paraphrase, not just the original
         sentence with a word or two swapped?
   - [ ] Are `policy_areas` tags sensible?
   - [ ] Is `strength` classification reasonable — are actual foundational
         commitments tagged "core," not buried as "implied"?
   - [ ] Roughly how many positions came out? (A full manifesto should
         yield dozens, not 3 and not 500 — if you get either extreme,
         the prompt likely needs tuning before you process anything else)

Do not proceed to Step 5 until you've manually read through one real
extraction output and trust it. This is the step most likely to need a
second pass on the prompt.

---

## Step 5 — Embedding pipeline (`src/embed_store.py` + `scripts/run_embedding.py`)

**Goal:** get extracted positions into ChromaDB, in both collections.

**Tell Claude Code:**

> Create `src/embed_store.py` with:
> - `get_chroma_client()` — a `PersistentClient` pointed at the configured
>   directory.
> - `get_collections(client)` — `get_or_create_collection` for both the
>   English and multilingual collection names from config, using cosine
>   distance. get_or_create (not create) so re-running is safe.
> - `load_extracted_file(path)` — reads back a JSON file from
>   `data/extracted/` into `PositionStatement` objects via
>   `from_metadata_dict`.
> - `embed_and_store(statements, batch_size=50)` — batches the embedding
>   calls (don't call the embedding APIs one statement at a time — slow
>   and wasteful). For each batch: get `to_embedding_text()` for all
>   statements, embed via `embed_english`, upsert into the English
>   collection with ids/embeddings/metadatas/documents; then embed via
>   `embed_multilingual(texts, is_query=False)` (these are corpus
>   documents being indexed, not queries), upsert into the multilingual
>   collection. Use `upsert` not `add` so re-running on the same ids
>   updates rather than duplicates.
> - `embed_file(extracted_path)` — convenience wrapper: load one file,
>   embed and store it, return counts.
>
> Then `scripts/run_embedding.py` as a CLI: with no args, processes every
> JSON file in `data/extracted/`; with `--file <path>`, just that one.
> After successfully embedding a file, flip its `embedded` flag to true
> in the manifest.

**Verify before continuing:**
- [ ] Run it on the manifesto JSON from Step 4.
- [ ] Check collection counts after: `english_col.count()` and
      `multi_col.count()` should match the number of positions extracted.
- [ ] Spot-check: query the multilingual collection directly with a
      simple Tamil or English phrase related to a known position
      (e.g. something about language policy) and confirm the nearest
      result is actually that position, not something unrelated. This
      is your first real signal on whether the embedding choice works
      for this corpus before building the full check function on top of it.

---

## Step 6 — The validation function (`src/ideology_check.py` + `scripts/run_check.py`)

**Goal:** the function every other engine will call. This is the deliverable
of Phase 0.

**Tell Claude Code:**

> Create `src/ideology_check.py` with:
> - `_retrieve_relevant_positions(query_text, n_results=5)` — embeds the
>   query with `embed_english` AND `embed_multilingual(..., is_query=True)`,
>   queries both ChromaDB collections, merges results, deduplicates by id
>   (same position can surface from both collections), sorts by distance,
>   returns the top results as plain dicts ready to serialize into a
>   prompt. Query both collections even for English-looking input — a
>   multilingual embedding sometimes surfaces a Tamil-sourced position an
>   English-only embedding would miss.
> - `ideology_check(proposed_text, topic_hint=None)` — the main entry
>   point. If `topic_hint` given, prepend it to the query for retrieval
>   bias. Retrieve relevant positions; if none found, return a low-
>   confidence "aligned" verdict with an explanation that the corpus may
>   not cover this area yet (never silently fail or hallucinate a verdict
>   against nothing). Otherwise call `judge_alignment`, attach the
>   retrieved positions and latency to the result, return it.
> - `explain_verdict_for_humans(result)` — formats a verdict dict as
>   readable text for manual CLI testing, flagging core_position_violated
>   prominently if true.
>
> Then `scripts/run_check.py`: a CLI taking a text argument (and optional
> `--topic` hint, `--show-retrieved` flag), running `ideology_check`, and
> printing the human-readable verdict.

**Verify before continuing:**
- [ ] Run `run_check.py` against 3-4 statements you already know the
      answer to (e.g. something clearly aligned with what's in your
      manifesto extraction, something you deliberately wrote to
      contradict it). Read the verdicts. Do they make sense?
- [ ] Check latency — note the `latency_seconds` in the output. If this is
      consistently several seconds, that's fine for a backend check called
      once per draft output, but worth knowing now rather than discovering
      it later when something downstream is calling this in a tight loop.

---

## Step 7 — Acceptance test: the 20-statement check

**This is the actual exit criterion for Phase 0** — not "the code runs,"
but "a DMK-literate person would agree with the verdicts."

**Tell Claude Code:**

> Create `tests/test_ideology_check.py` with a list of 20 test cases — 10
> statements that should verify as "aligned" (real or clearly-consistent
> DMK positions) and 10 that should come back "misaligned" or
> "partially_aligned" (deliberately written to contradict well-documented
> DMK positions — Hindi imposition opposition, federalism/state autonomy,
> anti-caste social justice, secularism, welfare governance). Structure it
> as a parametrized pytest with an `expected_verdict` field per case and a
> `note` explaining why. Mark the whole file `pytest.mark.integration`
> since it makes real API calls against a populated corpus and shouldn't
> run in a fast CI loop by default.

**This is the step where you, personally, do the real work — not Claude
Code.** The placeholder statements an LLM generates for "known DMK
positions" need a real review:

1. **Write or refine the 20 statements yourself**, grounded in what's
   actually in your extracted corpus, not generic Dravidian-movement
   trivia. Pull specific topics straight from your Step 4 extraction
   output.
2. **Run the suite.** `pytest tests/test_ideology_check.py -m integration -v`
3. **For every failure, read the explanation, not just the pass/fail.**
   A wrong verdict might mean: (a) the corpus doesn't have enough relevant
   material extracted yet — solution is more source documents, not a code
   fix; (b) the retrieval is pulling the wrong positions — solution might
   be embedding model or prompt tuning; (c) the judge prompt itself is
   too lenient or too strict — solution is prompt iteration.
4. **Have an actual DMK-literate person review the verdicts**, not just
   you, before trusting this. The roadmap is explicit that this is the
   step that determines whether Layer 1 can safely build on top of this.

**Phase 0 exit criteria — all must be true:**
- [ ] At minimum, the 2024 manifesto + available Stalin CM speeches are
      extracted and embedded (tier_1 from your priority list)
- [ ] `ideology_check()` returns a verdict in well under 5 seconds for a
      typical input
- [ ] 20/20 (or close — document and understand any disagreement) of your
      manual test statements produce verdicts a DMK-literate person agrees
      with
- [ ] The manifest file correctly tracks what's been extracted and
      embedded, and you can re-run extraction/embedding idempotently
      without duplicating data
- [ ] You have personally read enough of the extracted JSON and enough
      verdicts to trust this, not just "the tests are green"

Only once every box above is checked should Layer 1 (Ingestion Engine)
start calling into `ideology_check()`.

---

## A note on working with Claude Code specifically

- **Give it one step at a time.** If you paste all 7 steps at once, it
  will likely build all 7 in one shot — including Step 7's test cases
  before Step 4's real extraction has even been manually verified. That
  defeats the verification gates that are the actual point of this plan.
- **When it writes the extraction or validation prompts, read them
  yourself before running anything against real API spend.** Prompt
  quality is the single biggest lever on output quality in this whole
  layer — more than any architectural choice.
- **Ask it to show you sample output before scaling up.** "Extract just
  the first 1000 words of the manifesto and show me the JSON" before
  "extract the whole 40-page document" — catches prompt problems cheaply.
- **If a step's verification fails, stay on that step.** Don't let Claude
  Code "fix it going forward" by patching the next step instead of the
  one that's actually broken.
