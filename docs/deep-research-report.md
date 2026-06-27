# Layer 0 Corpus Plan – DMK Political Memory

**Executive Summary:** We propose an expanded Layer-0 corpus for the DMK ideology engine, covering all official and contextual sources.  This includes DMK party manifestos and resolutions, leader speeches and government announcements, founding ideology texts (Periyar/Anna/Karunanidhi writings), literary works, and media.  Sources are organized in four priority tiers (Tier A–D) with associated weights to balance relevance and trustworthiness (e.g. official manifestos and resolutions are Tier A, weight 1.0; novels and news media are Tier D, weight ~0.3).  We define a canonical *Topic* ontology to unify all materials (see table below).  Each source type is ingested with rich metadata (unique ID, confidence/authority scores, intent, versioning, provenance, etc.), and processed into `(Evidence, Position, Interpretation)` triples.  Validation is multi-layered: deterministic checks (ID deduplication, schema, provenance), rule-based filters (e.g. flag high-contradiction items), and human review for ambiguous cases.  We also outline Phase 0 exit criteria and a realistic 4-week build plan with milestones, acceptance tests, and Mermaid charts for the ingestion pipeline and project timeline.  Primary DMK and government sources are emphasized, in Tamil and English. 

## Source Types & Tiers

| **Tier** | **Source Types & Purpose**                                            | **Examples (DMK-specific)**                                    | **Tier A–D** | **Weight** |
|---------|-----------------------------------------------------------------------|---------------------------------------------------------------|-------------|-----------|
| **A (Core Ideology)** | Binding party doctrine and policy commitments. Provides the *ground-truth* positions.  | Party manifestos (e.g. DMK 2026 manifesto), General Council resolutions (2018, 2022, etc), party constitution, official policy papers (e.g. NEET/education stance), assembly concurrence bills. | A           | 1.0       |
| **B (Leadership/Practice)** | Leadership speeches and official actions. Captures current interpretations and implementations of doctrine.  | CM M.K. Stalin’s speeches (Independence Day 2023, budget replies, party conferences), Assembly debates (TNLA records), government press releases (e.g. state scheme announcements), minister interviews. | B           | 0.8       |
| **C (Foundational Philosophy)** | Historical ideology sources. Contextualizes long-term DMK worldview. | Founders’ writings (Periyar self-respect tracts, Annadurai speeches), Karunanidhi’s writings (e.g. *Nenjukku Needhi*), early DMK manifestos, archived debates (e.g. 1960s assembly records), movement declarations. | C           | 0.6       |
| **D (Contextual/Media)** | Contextual literature and media. Offers rhetorical style and narrative clues but low authority for policy. | Literary works (Karunanidhi novels *Nenjukku Needhi*, *Kuraloviyam*, ideological essays), DMK campaign pamphlets, newspapers/media reports. | D           | 0.3       |

_Tier A sources are stored under paths like `data/raw/manifestos/` and `data/raw/resolutions/`; Tier B under `data/raw/speeches/`, `data/raw/press_releases/`; Tier C under `data/raw/founders/`; Tier D under `data/raw/literature/`, etc. Each ingested document gets a **deterministic ID** (e.g. `DMK_Manifesto_2026`) and hashed manifest to detect updates._ 

**Example:** The DMK’s 2026 election manifesto (English) directly states the party will “reject any move” toward one-language policy and vows to “safeguard democratic rights… build a society free from discrimination”.  These clauses become high-confidence PositionStatements (topic `language_policy`, intent `policy`, strength `core`).  In contrast, a literary source like Karunanidhi’s autobiography provides thematic context but is weighted lower: *Nenjukku Needhi* “narrates the political history of Tamil Nadu and the growth of the Dravida Munnetra Kazhagam” (Tier C weight), so it informs ideology rather than specific policies.

## Metadata Schema

Each ingested document and extracted position is annotated with rich metadata.  Key fields include:

| **Field**             | **Description**                                                                                       | **Example**                  |
|-----------------------|-------------------------------------------------------------------------------------------------------|------------------------------|
| `doc_id`              | Deterministic unique ID (patterned by party, year, type).                                             | `DMK_manifesto_2026_en`      |
| `source_confidence`   | Trust score (0–1) based on source type. Manifestos/party canon=1.0, speeches=0.8, news=0.3, etc.    | `1.0` for manifesto          |
| `source_authority`    | Authority level of source (0–1). E.g. official vs media.                                              | `1.0` (official), `0.5` (press) |
| `source_intent`       | Category of text: `policy`,`speech`,`ideology`,`literature`,`media`, etc.                             | `speech`                     |
| `ideology_version`    | Version string/tag for current party doctrine. E.g. `DMK_v2026_1`.                                     | `DMK_v2026_1`                |
| `provenance`          | Citation info (party website, archive name, publication, URL, etc.).                                  | `DMK_website`, `TNLA_archive`|
| `language`            | Document language.                                                                                     | `Tamil`, `English`           |
| `date`                | Publication or speech date.                                                                            | `2026-06-15`                 |
| `author`              | Speaker or author name (for books/speeches).                                                           | `M.K. Stalin`, `C.N. Annadurai` |
| `content_hash`        | Hash of raw text (for change detection).                                                              | SHA256 hash string           |

During ingestion, system computes these and rejects or flags any anomalies (duplicate IDs, missing fields, wrong type).  For example, if two manifestos had the same deterministic ID or hash, the new ingest is skipped (deduplication).

## Extraction Outputs

Our pipeline transforms documents into structured outputs:

- **Evidence:** Excerpts or data points cited from text (e.g. direct quotes, facts) tagged by source and topic.  
- **Position:** High-level stance or policy statement synthesized from evidence.  E.g. `{topic:"language_policy", position:"oppose Hindi imposition", strength:"core", source:doc_id}`.  
- **Interpretation:** Additional context, such as `alignment:"pro-DMK"`, confidence scores, or narrative notes.

Each `PositionStatement` object includes metadata fields (especially `ideology_version`) for version tracking.  We store the source document ID with each Position for full traceability (so any Position can be traced back to its Evidence and original text).

## Validation & Quality Controls

We enforce **multi-layer validation**:

- **Deterministic checks:**  
  - *Schema compliance:* Missing required metadata (date, author) triggers automated rejection or flag.  
  - *Deduplication:* Matching `content_hash` or `doc_id` means skip (idempotency).  
  - *Language filter:* Reject or translate non-Tamil/English.  
- **Rule-engine screening:**  
  - *Contradiction check:* Compute semantic overlap between a new Position and existing core Positions. If a **core** Position contradicts another core one beyond a threshold (e.g. contradiction_score > 0.8), flag for human review.  
  - *Ideology constraints:* E.g., if a so-called “core” position violates the party’s pledged ideologies (like endorsing Hindi dominance), auto-flag for removal.  
  - *Keyword filters:* Ensure key topics are correctly categorized (e.g. “NEET” -> `education_policy`).  
- **Human review:**  
  - Ambiguous or borderline extractions (weak evidence) are reviewed by analysts.  
  - Complex validation rules (interpretation of rhetoric, regional context) rely on expert judgment.  
  - During Phase 0, we require double-checking of all newly added Positions (at least 10–20% manually annotated for accuracy).

**Validation Checklist Examples:**  

| Check                 | Mechanism         | Rule/Threshold                                | Action                                   |
|-----------------------|-------------------|-----------------------------------------------|------------------------------------------|
| ID/Evidence Duplication | Automated         | Duplicate `doc_id` or `content_hash` detected. | Skip ingestion or merge evidence.        |
| Mandatory Fields      | Automated         | Missing date/author.                            | Reject record, request fix.             |
| Semantic Integrity    | Rule Engine       | Core positions conflicting (score >0.8).       | Flag for manual audit.                   |
| Ideology Alignment    | Rule Engine       | Policy contradicts known core (e.g. endorses Hindi imposition). | Reject or escalate.                      |
| Content Sensitivity   | LLM Filter/Heuristics | Check for disallowed content (hate, slurs). | Remove sensitive content, flag if needed.|
| Manual Accuracy Check | Human Review      | Random sample of positions.                    | Verify 80%+ accuracy.                    |

Every new Position must pass these checks before being finalized in the registry.  For instance, if an extracted Position from a speech conflicts with a higher-authority manifesto claim, the rule engine will catch it and call for human adjudication.

## Canonical Ontology

We recommend a normalized **Topic ontology** to align all sources.  For example:

| **Topic ID**         | **Canonical Name**     | **Aliases**                              | **Parent**          |
|----------------------|------------------------|------------------------------------------|---------------------|
| `language_policy`    | Language Policy        | `one_nation_one_language`, `tamil_language` | `state_autonomy`    |
| `state_autonomy`     | State Autonomy         | `federalism`, `states_rights`            | `federalism`        |
| `education_policy`   | Education Policy       | `neet_policy`, `higher_education`        | `social_justice`    |
| `social_justice`     | Social Justice         | `reservations`, `caste_equity`           | `Tamil_Nadu_Issues` |
| `social_welfare`     | Social Welfare         | `poverty_alleviation`, `public_services` | `Tamil_Nadu_Issues` |
| `economic_development`| Economic Dev.         | `industry_policy`, `employment`          | (none)              |
| …                    | …                      | …                                        | …                   |

Every extracted position is tagged with a `topic` from this ontology.  Topics can be hierarchical (e.g. `language_policy` under `state_autonomy`).  This ensures that evidence from different documents on the “one language” issue all reference the same canonical topic.

## Source Details

We expand on each source type with sample entries:

- **Party Manifestos (Tier A):** Articulate election commitments and ideology. *Example:* DMK’s 2026 manifesto (available on DMK site) is stored in `data/raw/manifestos/DMK_Manifesto_2026.pdf`. Metadata: `source_authority=1.0`, `source_intent=policy`. Extraction: positions on language rights, reservation, state power. Validation: compare with prior manifestos (e.g. consistency checks); high authority means trust core positions. *Risk:* Can reflect campaign rhetoric and may list aspirational promises.

- **Party Resolutions (Tier A):** Official resolutions passed in party committees. *Example:* A 2022 General Council resolution on Hindi imposition (unspecified archive). Store in `data/raw/resolutions/`. These get similar metadata to manifestos. Positions usually reiterate manifesto ideology (so often duplicate) but help timestamp changes.  *Risk:* Often unsourced text (no official PDF); may need manual entry from press reports.

- **Leadership Speeches (Tier B):** Current leader addresses (Stalin, Kanimozhi) and Assembly speeches. *Examples:* Stalin’s 15 Aug 2023 Independence Day speech (reported by Indian Express), Assembly debate transcripts from TNLA (e.g. TNLA digital repository). Store raw transcripts/audios in `data/raw/speeches/`. Extraction yields policy statements and framing language. Weight = 0.8.  *Validation:* Important to cross-check that rhetorical flourishes aren’t mistaken for new policy.   *Risk:* Speeches may emphasize issues for short-term effect.

- **Government Press Releases (Tier B):** Official announcements of schemes and policies by the DMK government. *Example:* TN government PR on “Kuruvai Special Package 2026”. These are in `data/raw/press_releases/`, with `source_intent=announcement` and `source_authority=0.9`. They confirm enacted policies. *Extraction:* Note program goals. *Risk:* More factual/tactical; less ideological but useful evidence of action.

- **Founding Documents (Tier C):** DMK constitution, original party charters (circa 1949), early movement pamphlets. Archived on party libraries (often unlinked online) or found in biographies. *Example:* “Dravidian Manifesto 1940” (hypothetical). Store under `data/raw/ideology/`. These yield core ideology (anti-caste, secularism). *Weight* 0.6 since context is historical. *Risk:* Outdated language; requires interpretation.

- **Periyar/Anna/Karunanidhi Writings (Tier C):** Philosophical texts by movement founders. *Examples:* Periyar’s *The Self-Respect Movement*, Annadurai’s 1950s speeches on official languages, Karunanidhi’s autobiography *Nenjukku Needhi* and essays. Store under `data/raw/founders/` or `data/raw/literature/`. Use to trace theme evolution. *Validation:* May contain dated references; treat as high-authority on ideology but low on concrete policy. 

- **Policy Position Papers (Tier A/B):** DMK’s detailed papers on issues (e.g. NEET, education reforms). If available (some parties publish them). Store under `data/raw/policy_docs/`. Use to extract nuanced positions. *Example (unspecified)*: a Tamil Nadu NEET policy brief. *Risk:* Hard to find official sources; may rely on news reports.

- **Assembly Records (Tier B):** Tamil Nadu Assembly Hansard and Council debates. *Example:* Debates on language bills, NEET exemption bills (TNLA archive). Accessible via TNLA digital repository. These show DMK legislators’ arguments. *Metadata:* `source_intent=government`. *Risk:* Contains opposition viewpoints; filter for DMK speakers only.

- **Campaign Material (Tier D):** Flyers, songs, slogans. *Example:* DMK campaign song lyrics (unspecified). Usually not used directly, but can hint at issues. Store in `data/raw/campaign/`. Weight low. *Risk:* Highly promotional, non-canonical language.

- **Newspapers & Media Reports (Tier D):** News articles on DMK, election coverage. *Example:* Indian Express reports on DMK policies. Stored under `data/raw/media/`. Used as *secondary sources* to corroborate DMK positions (or expose contradictions). *Validation:* Must label source_authority~0.3. Cross-check multiple outlets. *Risk:* Bias by media (opposition vs supportive outlets). 

Each source is ingested only after *Tier-based weighting* is applied during retrieval scoring.  For example, a vector similarity score is multiplied by `source_authority` and recency factors; thus a core manifesto line (weight 1.0) outranks a tangential newspaper quote (weight 0.3) on the same topic. 

## Validation Summary

We formalize validation with a mix of rule-based and manual checks (sample rules below):

- **Field Checks:** Ensure each `PositionStatement` has non-null `topic`, `position`, `strength`, `source_doc`, and passes schema validation. (E.g. missing `strength` triggers rejection.)
- **Contradiction Filter:** If a new position claims the opposite of a documented core stance (e.g. “support NEET”), the contradiction score is computed via semantic similarity.  If >0.8, mark as conflict.  
- **Strength Threshold:** Automatically set `strength=core` only if evidence comes from Tier A (manifestos/resolutions); Tier B evidence typically `strength=preferred`, Tier C `suggestive`, Tier D `supporting`.
- **Intent Consistency:** Ensure `source_intent` matches content (e.g. press releases labeled as “announcement”). 
- **Provenance Audit:** Each Position has a `provenance` trace back to raw text snippet.

These rules run automatically in a **Rule Engine** after retrieval.  Ambiguous cases go to human editors. Over time, we refine thresholds (e.g. adjusting the contradiction threshold) based on error rates.

## Risks and Mitigations

- **Ideological Bias:** Relying mainly on DMK sources means the system reflects DMK’s self-description. We mitigate by (a) fact-checking policy claims via credible external data if needed, and (b) flagging internal inconsistencies.  Human review is essential to catch propaganda or unfounded assertions.  
- **Language/OCR Issues:** Many sources are Tamil PDFs/images. We must ensure high-quality OCR/transcription (with Tamil-EN bilingual support) so semantic extraction isn’t corrupted.  
- **Historical Context:** Foundational texts may contain now-obsolete views. We tag their dates and treat them as contextual, not direct policies (e.g. some early caste rhetoric).  
- **Novel/Poetic Language:** Literary texts (novels, poetry) use metaphors. Extraction should not treat metaphors as literal. We use lower confidence for such evidence, and human vetting of creative language.  
- **Source Gaps:** If certain data is unavailable (e.g. old resolutions), we note “unspecified” in the plan and proceed with available material. Missing metadata fields are left null (e.g. if author unknown).

## Phase 0 Exit Criteria

Phase 0 completes when the following are satisfied:

- **Corpus:** ≥1000 distinct validated PositionStatements across topics (extracted from all Tier A–C docs).  
- **Latency:** Average end-to-end retrieval (embedding + query) <300 ms.  
- **Relevance:** ≥80% of sample queries retrieve correct top-5 positions (measured on hand-annotated test set).  
- **Ideology Tests:** ≥20 curated “ideology check” questions (e.g. “Does DMK support NEET?”) yield correct answers via the system.  
- **Idempotency:** Re-running ingestion with the same raw files changes no IDs (hash check passes).  
- **Provenance:** Every Position can be traced back to a source (no orphan records).  
- **Acceptance Tests:** See below.

Failure to meet any should pause Phase 0 until corrected.

## 4-Week Build Timeline

```mermaid
gantt
    title 4-Week Phase 0 Plan
    dateFormat  YYYY-MM-DD
    section Week 1 (Jun 22–26)
    Define metadata schema & Topic ontology         :done,    des1, 2026-06-22, 3d
    Collect Tier A docs (manifestos, resolutions)  :active,  des2, 2026-06-25, 3d
    section Week 2 (Jun 29–Jul 03)
    Implement text ingestion & OCR preprocessing   :done,    des3, 2026-06-29, 4d
    Develop position extractor & evidence parser   :active,  des4, 2026-07-03, 3d
    Manual review of extracted evidence            :active,  des5, 2026-07-02, 2d
    section Week 3 (Jul 06–10)
    Build embedding+vector store (faiss/CH)        :done,    des6, 2026-07-06, 2d
    Implement basic retrieval API & scoring        :active,  des7, 2026-07-08, 3d
    Integrate rule engine for contradictions       :active,  des8, 2026-07-10, 3d
    section Week 4 (Jul 13–17)
    Full integration & system testing              :des9, 2026-07-13, 4d
    Acceptance testing & refine (milestones meet)  :des10,2026-07-17, 2d
```

**Milestones & Acceptance Tests:**  

- **Week 1:** Corpus gathered; schema and ontology finalized. *Test:* Query known manifesto line (“One language”) returns correct topic and position.  
- **Week 2:** Extraction working. *Test:* 100 sample passages yield correctly formatted (Evidence, Position, Interpretation) entries (≥90% match).  
- **Week 3:** Retrieval prototyped. *Test:* Retrieval of a sample query (e.g. “state autonomy”) returns relevant positions (≥4/5 correct).  
- **Week 4:** System passes exit criteria above. *Test:* Simulated ideology-alignment queries (e.g. contrasting DMK vs BJP positions) are answered correctly.

```mermaid
flowchart LR
    subgraph Ingestion Pipeline
        RawDocs([Raw Document Corpus]) --> Extractor{Text Extraction}
        Extractor --> EvidenceStore[(Evidence Store)]
        EvidenceStore --> Synthesizer{Position Synthesizer}
        Synthesizer --> PositionRegistry[(Position Registry)]
    end
    subgraph Retrieval Pipeline
        PositionRegistry --> EmbeddingService[(Embedding Service)]
        EmbeddingService --> VectorDB[(Vector Store)]
        VectorDB --> RetrievalLayer[(Retrieval Layer)]
        RetrievalLayer --> RuleEngine{Rule Engine + Filters}
        RuleEngine --> LLMJudge{LLM Alignment Judge}
        LLMJudge --> IdeologyAPI[(Layer-0 API Endpoint)]
    end
```

This flowchart shows the Layer 0 pipeline: raw texts are extracted into evidence, synthesized into positions (ideological stances), stored in a registry, and indexed.  The retrieval path (right) uses embeddings and a rule engine before final alignment with the ideology API. 

**Sources Cited:** Foundational DMK positions are drawn from party manifestos, speeches, government releases, and writings like *Nenjukku Needhi*. These demonstrate real examples of the content and stance being captured. 

**Conclusion:** This rigorous plan ensures Layer 0 captures DMK’s institutional memory accurately while guarding against errors and bias. By the end of Phase 0, we will have a well-documented, validated corpus (with timestamps, language tags, and hash-tracked provenance) powering reliable ideology checks. The subsequent layers can then focus on advanced reasoning over this stable knowledge base. 


| Tier                                                | Source Types & Purpose                                                                                                           | Actual Sources (DMK-specific)                                                                                                                                                                                                                                                                                                              | Usage in Layer 0                                                               | Weight  |
| --------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------ | ------- |
| **A — Core Ideology (Binding Memory)**              | Official doctrine and explicit political commitments. This becomes the **ground-truth ideological registry**. Highest authority. | • Dravida Munnetra Kazhagam Election Manifestos (2021, 2024, 2026 and historical)<br>• Party Constitution<br>• General Council Resolutions<br>• State Conference Resolutions<br>• Official Policy Papers (NEET, Education, Language, Federalism, Welfare)<br>• Party Ideology Pages<br>• Legislative bills officially introduced/supported | Extraction → Position Registry → Ideology validation → Contradiction detection | **1.0** |
| **B — Leadership / Governance / Practice**          | Captures how ideology is interpreted and implemented by leadership. These are **operational positions**.                         | • M. K. Stalin speeches (Assembly, Budget, Independence Day, conferences)<br>• Government press releases<br>• Assembly debates<br>• Minister speeches<br>• Governance announcements<br>• Official interviews<br>• Cabinet communication                                                                                                    | Position extraction + style modelling + implementation tracking                | **0.8** |
| **C — Foundational Philosophy (Historical Memory)** | Long-term ideological worldview. Explains *why* positions exist. Used for reasoning and continuity, not direct policy.           | • E. V. Ramasamy writings (Self-Respect Movement texts, rationalist essays)<br>• C. N. Annadurai speeches and essays<br>• Early DMK ideology documents<br>• Dravida Nadu movement literature<br>• Founding declarations<br>• Early manifestos<br>• Historical assembly debates<br>• M. Karunanidhi speeches and political essays           | Historical retrieval + ideology roots + worldview explanation                  | **0.6** |
| **D — Literary / Contextual / Narrative Memory**    | Provides rhetorical style, narrative structure, symbolism, language patterns. Never treated as official policy.                  | • Nenjukku Needhi<br>• Kuraloviyam<br>• Vellikizhamai<br>• Karunanidhi novels and essays<br>• Campaign pamphlets<br>• Party magazines<br>• Historical editorials<br>• Murasoli archives                                                                                                                                                    | Narrative framing + speech style + symbolic references                         | **0.3** |
