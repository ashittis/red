"""Layer 0 Step 4 — turn one raw text file into validated PositionStatement
objects saved as JSON, with lineage tracked in a manifest.

Holds the DMK extraction prompt (layer-specific) and calls the shared Gemini
client. Per-entry error isolation: one malformed model output never kills the
document; one bad file never kills a batch.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.common.config import ROOT, settings
from backend.common.llm_clients import gemini_client, strip_json_fence
from backend.common.vocab import POLICY_AREAS
from .schema import SOURCE_TYPES, STRENGTHS, PositionStatement
from .topics import normalize_topic

log = logging.getLogger("layer0.extract")

# source_type -> deep-research Tier letter (default strength + authority).
_TYPE_TIER = {
    "manifesto": "A", "resolution": "A", "policy_doc": "A",
    "speech": "B", "press_release": "B", "assembly_record": "B",
    "leadership_archive": "B",
    "foundational_ideology": "C", "archive": "C", "academic_reference": "C",
    "party_publication": "C",
    "literature": "D",
}

_EXTRACTION_SYSTEM = """You are an expert analyst of DMK (Dravida Munnetra Kazhagam) \
political documents. Extract ATOMIC political position statements from the document.

Return ONLY a JSON array. Each element MUST have these keys:
- "topic": short canonical subject (e.g. "language_policy", "state_autonomy",
  "social_justice", "education_policy", "social_welfare", "secularism").
- "position": the stance, PARAPHRASED in English. Do NOT copy long verbatim
  sentences. One position per element. Keep it a single clear claim.
- "position_original_language": a SHORT Tamil fragment (<10 words) only if the exact
  wording is politically significant; otherwise null.
- "source_excerpt": a PARAPHRASE under 15 words pointing to where this came from.
  Never a long verbatim quote (copyright).
- "speaker": person who said it, or null for an institutional/party position.
- "year": integer year if determinable, else null.
- "policy_areas": a list drawn ONLY from this fixed vocabulary:
  {policy_areas}. Use [] if none apply. Never invent tags outside this list.
- "strength": how foundational the position is. BE STRICT with "core" — only a
  handful of positions per document qualify.
    core   = a foundational, near-immutable ideological pillar of the Dravidian
             movement / DMK identity ONLY. The pillars are: opposition to Hindi
             imposition & primacy of Tamil; state autonomy & federalism; social
             justice, reservation & anti-caste; secularism, rationalism & self-respect.
    stated = an explicit policy position, demand, scheme, project, or specific promise
             in this document. MOST manifesto promises are "stated", NOT "core"
             (e.g. building infrastructure, a welfare scheme, an economic target).
    implied = inferred, contextual, rhetorical, or historical framing.
  Default to "stated" unless the position is clearly one of the foundational pillars.

Rules:
- Paraphrase everything except short quoted fragments under 10 words where exact
  wording is politically significant (e.g. a specific pledge).
- Extract every distinct position you can find. A full manifesto yields dozens.
- Output the JSON array and nothing else.
"""

# Sparse, theme-level prompt for BOOKS / LITERATURE / founders' writings. Prose is
# narrative, not policy pledges — extracting every sentence would flood the corpus
# with junk. Here we pull only durable ideological themes, values, and rhetorical
# stances, sparingly, and never as "core" policy.
_LITERATURE_SYSTEM = """You are a scholar of Dravidian-movement thought analysing a \
literary / ideological / historical text (e.g. Periyar's writings, Annadurai's essays, \
Kalaignar's novels). This is PROSE, not a policy document — do NOT extract every sentence.

Extract ONLY durable, distinctive IDEOLOGICAL THEMES and values the text expresses about
Dravidian ideology, Tamil identity, social reform, rationalism, self-respect, social
justice, or governance philosophy. Be SPARSE — a chapter yields a few themes, not dozens.

Return ONLY a JSON array. Each element MUST have:
- "topic": canonical subject (e.g. "dravidian_ideology", "social_justice", "secularism",
  "tamil_culture", "language_policy").
- "position": the ideological theme/value, paraphrased in English as a clear claim.
- "position_original_language": a SHORT Tamil fragment (<10 words) only if distinctive; else null.
- "source_excerpt": a PARAPHRASE under 15 words (never long verbatim — copyright).
- "speaker": the author, or null.
- "year": integer if determinable, else null.
- "policy_areas": list ONLY from: {policy_areas}. Use [] if none apply.
- "strength": "implied" for almost everything here. Use "stated" ONLY for an explicit,
  unambiguous ideological declaration. NEVER "core" (books are not binding policy).

Rules:
- Skip plot, narrative description, and ornamental prose. Themes only.
- Do not treat metaphor or fiction as literal policy.
- Output the JSON array and nothing else.
"""

# source_types that get the sparse thematic treatment instead of full extraction.
THEMATIC_TYPES = {
    "literature", "foundational_ideology", "archive",
    "academic_reference", "party_publication",
}


def extract_positions_from_document(
    document_text: str,
    source_title: str,
    source_type: str,
    model: Optional[str] = None,
) -> list[dict]:
    """Send a document to Gemini, get back a list of raw position dicts.
    Uses the sparse thematic prompt for books/literature, full extraction otherwise.
    Raises ValueError if the response isn't a valid JSON array."""
    from google.genai import types

    cfg = settings()["extraction"]
    model_name = model or cfg["model"]
    template = _LITERATURE_SYSTEM if source_type in THEMATIC_TYPES else _EXTRACTION_SYSTEM
    system = template.format(policy_areas=", ".join(POLICY_AREAS))
    user = (
        f"Document title: {source_title}\n"
        f"Document type: {source_type}\n\n"
        f"--- DOCUMENT START ---\n{document_text}\n--- DOCUMENT END ---"
    )
    resp = gemini_client().models.generate_content(
        model=model_name,
        contents=user,
        config=types.GenerateContentConfig(
            system_instruction=system,
            temperature=cfg["temperature"],
            max_output_tokens=cfg["max_output_tokens"],
            response_mime_type="application/json",
            # Hard per-call timeout (ms) so a hung request fails fast instead of
            # freezing the whole sequential run; the caller isolates the chunk.
            http_options=types.HttpOptions(timeout=cfg.get("request_timeout_ms", 120000)),
        ),
    )
    raw = strip_json_fence(resp.text)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Output likely hit the token cap and got truncated mid-array. Rather than
        # lose the whole chunk, salvage every complete object before the break.
        data = _salvage_json_array(raw)
        if data is None:
            raise ValueError(f"Gemini returned unparseable JSON: {raw[:300]}…")
        log.warning("recovered %d positions from a truncated JSON response", len(data))
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON array, got {type(data).__name__}")
    return data


def _salvage_json_array(raw: str) -> Optional[list]:
    """Recover the valid leading objects from a truncated JSON array string.
    Walks complete top-level {...} objects until the first incomplete one."""
    objs: list = []
    depth = 0
    in_str = False
    esc = False
    start = None
    for i, ch in enumerate(raw):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    objs.append(json.loads(raw[start : i + 1]))
                except json.JSONDecodeError:
                    break
                start = None
    return objs or None


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _doc_id(source_title: str) -> str:
    slug = "".join(c if c.isalnum() else "_" for c in source_title.strip()).strip("_")
    return slug[:60].lower() or "doc"


def _authority_for(source_type: str) -> float:
    return float(settings().get("source_authority", {}).get(source_type, 0.5))


def _default_strength_for(source_type: str) -> str:
    tier = _TYPE_TIER.get(source_type, "B")
    return settings().get("tier_strength", {}).get(tier, "stated")


def _coerce_policy_areas(raw, source_title: str) -> list[str]:
    """Drop (and warn) any invented tag outside the closed vocab. Never crash."""
    if not isinstance(raw, list):
        return []
    out = []
    for tag in raw:
        if tag in POLICY_AREAS:
            out.append(tag)
        else:
            log.warning("dropping invented policy_area %r from %s", tag, source_title)
    return out


def _build_statement(
    entry: dict, source_title: str, source_type: str, source_language: str,
    doc_id: str, provenance: Optional[str],
) -> Optional[PositionStatement]:
    raw_topic = (entry.get("topic") or "").strip()
    position = (entry.get("position") or "").strip()
    if not raw_topic or not position:
        log.warning("skipping entry missing topic/position in %s", source_title)
        return None

    # Normalize the model's free-form topic onto the canonical ontology.
    topic, matched = normalize_topic(raw_topic)
    if not matched:
        log.info("unmapped topic %r -> kept as %r (consider adding to topics.yaml)",
                 raw_topic, topic)

    strength = entry.get("strength")
    if strength not in STRENGTHS:
        strength = _default_strength_for(source_type)
    authority = _authority_for(source_type)
    cfg = settings()

    return PositionStatement(
        topic=topic, position=position, source_type=source_type,
        source_title=source_title, strength=strength,
        source_excerpt=(entry.get("source_excerpt") or "")[:200],
        source_language=source_language, source_doc_id=doc_id, provenance=provenance,
        source_confidence=authority, source_authority=authority,
        speaker=entry.get("speaker") or None,
        year=entry.get("year") if isinstance(entry.get("year"), int) else None,
        position_original_language=entry.get("position_original_language") or None,
        ideology_version=cfg.get("ideology_version"),
        policy_areas=_coerce_policy_areas(entry.get("policy_areas"), source_title),
    )


def _chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Split text into overlapping chunks on paragraph boundaries.

    Chunking makes the model extract THOROUGHLY — a single huge pass tends to
    under-extract long documents. Overlap prevents losing positions that straddle
    a boundary; the deterministic-id dedup in extract_document removes the repeats.
    """
    paras = [p for p in text.split("\n\n") if p.strip()]
    if not paras:
        return [text] if text.strip() else []

    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for para in paras:
        if cur_len + len(para) > size and cur:
            chunks.append("\n\n".join(cur))
            # start next chunk with a tail of the previous one for overlap
            tail, tlen = [], 0
            for p in reversed(cur):
                if tlen >= overlap:
                    break
                tail.insert(0, p)
                tlen += len(p)
            cur, cur_len = list(tail), tlen
        cur.append(para)
        cur_len += len(para)
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def extract_document(
    file_path: str | Path, source_title: str, source_type: str,
    source_language: str, provenance: Optional[str] = None, model: Optional[str] = None,
) -> tuple[list[PositionStatement], str]:
    """Extract one raw text file → (statements, content_hash). Chunked + deduped."""
    if source_type not in SOURCE_TYPES:
        raise ValueError(f"source_type {source_type!r} not in {SOURCE_TYPES}")
    if source_language not in ("ta", "en", "mixed"):
        raise ValueError("source_language must be ta / en / mixed")

    path = Path(file_path)
    text = path.read_text(encoding="utf-8")
    chash = _content_hash(text)
    doc_id = _doc_id(source_title)

    cfg = settings()["extraction"]
    chunks = _chunk_text(text, cfg.get("chunk_chars", 8000), cfg.get("chunk_overlap_chars", 800))
    log.info("extracting %s in %d chunk(s)", source_title, len(chunks))

    retries = cfg.get("chunk_retries", 1)
    statements: list[PositionStatement] = []
    seen: set[str] = set()
    for ci, chunk in enumerate(chunks, 1):
        raw_entries = None
        for attempt in range(retries + 1):  # per-chunk isolation + retry on hang/error
            try:
                raw_entries = extract_positions_from_document(chunk, source_title, source_type, model)
                break
            except Exception as e:
                if attempt < retries:
                    log.warning("chunk %d/%d attempt %d failed (%s) — retrying",
                                ci, len(chunks), attempt + 1, type(e).__name__)
                else:
                    log.error("chunk %d/%d failed for %s after %d attempts: %s",
                              ci, len(chunks), source_title, retries + 1, e)
        if raw_entries is None:
            continue
        for entry in raw_entries:
            if not isinstance(entry, dict):
                log.warning("skipping non-dict entry in %s", source_title)
                continue
            stmt = _build_statement(entry, source_title, source_type, source_language, doc_id, provenance)
            if stmt is None or stmt.id in seen:
                continue
            seen.add(stmt.id)
            statements.append(stmt)
        log.info("  chunk %d/%d → %d unique positions so far", ci, len(chunks), len(statements))

    log.info("extracted %d positions from %s", len(statements), source_title)
    return statements, chash


def save_extracted(statements: list[PositionStatement], output_path: str | Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = [s.to_metadata_dict() for s in statements]
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def _manifest_path() -> Path:
    return ROOT / settings()["paths"]["manifest"]


def load_manifest() -> dict:
    p = _manifest_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def update_manifest(
    source_file: str | Path, output_file: str | Path, source_title: str,
    content_hash: str, n_positions: int,
) -> None:
    """Map each raw source file -> {hash, output, count, time, embedded}.
    The content hash detects a changed source needing re-extraction."""
    p = _manifest_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    key = str(Path(source_file).resolve())  # absolute key — stable across CWDs/scripts
    prev = manifest.get(key, {})
    same = prev.get("content_hash") == content_hash
    manifest[key] = {
        "source_title": source_title,
        "content_hash": content_hash,
        "output_file": str(Path(output_file)),
        "n_positions": n_positions,
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "embedded": prev.get("embedded", False) if same else False,
    }
    p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
