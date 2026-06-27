"""Leader headshot resolution — Wikipedia/Wikimedia first, Election Commission fallback.

`resolve_photo_url(name)` tries each source in order and returns the first usable image
URL, or None (the frontend then renders an initials avatar — never a broken image). This
is run offline by `scripts/resolve_leader_photos.py`, which caches the result into each
profile JSON, so the API serves a static URL and never blocks a request on a network call.

Sources, in priority order:
  1. Wikipedia REST summary — `…/page/summary/<Title>` exposes a `thumbnail`/`originalimage`
     for the page's lead photo. Public figures almost always have one; images are CC/PD.
  2. Election Commission of India — a fallback for leaders WITHOUT a Wikipedia page (e.g. a
     newly added local candidate). The ECI has no stable public *image* API, so this is a
     documented seam: plug in an affidavit/candidate-photo source here. Returns None today.
"""
from __future__ import annotations

import logging
import re
import urllib.parse
import urllib.request

log = logging.getLogger("layer3.photos")

_UA = "RED-Layer3/0.1 (political-research; contact: admin@lorvenaistudio.com)"
_TIMEOUT = 15


def _get_json(url: str) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            import json
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # network/parse errors are non-fatal — fall through to next source
        log.warning("fetch failed for %s: %s", url, e)
        return None


def _summary_image(title: str, lang: str) -> str | None:
    quoted = urllib.parse.quote(title.replace(" ", "_"))
    data = _get_json(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quoted}")
    if not data or data.get("type", "").endswith("not_found"):
        return None
    # Prefer the page's thumbnail (already sized for UI); fall back to the original.
    for key in ("thumbnail", "originalimage"):
        src = (data.get(key) or {}).get("source")
        if src:
            return src
    return None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _search_title(name: str, lang: str) -> str | None:
    """Best page title for a name, handling spacing/disambiguation (e.g. 'Duraimurugan'
    -> 'Durai Murugan'). Guards against wrong-person matches: only accepts a hit whose
    title actually matches the name (despaced), so a fuzzy search can't return an
    unrelated page (e.g. an election list) and put a stranger's face on a card."""
    q = urllib.parse.quote(f"{name} politician")
    data = _get_json(
        f"https://{lang}.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&srlimit=5&format=json"
    )
    hits = ((data or {}).get("query") or {}).get("search") or []
    nn = _norm(name)
    for h in hits:
        tn = _norm(h.get("title", ""))
        if tn and (tn == nn or nn in tn or tn in nn):
            return h["title"]
    return None


def wikipedia_photo(name: str, lang: str = "en") -> str | None:
    """Lead-photo URL from the Wikipedia REST summary. Tries the name as a title first,
    then a search fallback for variant spellings/disambiguation. None if no image found."""
    src = _summary_image(name, lang)
    if src:
        return src
    title = _search_title(name, lang)
    if title and title.lower() != name.lower():
        return _summary_image(title, lang)
    return None


def eci_photo(name: str) -> str | None:
    """Election Commission fallback for leaders with no Wikipedia page.

    The ECI publishes candidate photos only inside per-election affidavit/candidate pages,
    with no stable public image endpoint to query by name. Until a concrete source is wired
    (e.g. an affidavit-photo scraper or an internal asset store), this returns None so the
    resolver degrades to an initials avatar rather than a guessed/broken URL.
    """
    log.info("eci_photo: no public ECI image source wired yet for %r (returning None)", name)
    return None


def resolve_photo_url(name: str) -> str | None:
    """Try each source in priority order; return the first usable URL or None."""
    return wikipedia_photo(name) or eci_photo(name)
