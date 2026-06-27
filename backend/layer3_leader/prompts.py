"""Layer-specific prompts for the Leader Engine.

The system prompt is permanently DMK-framed AND restates the post-2026 reality
(DMK in OPPOSITION; TVK/Vijay governs) — the same posture Layer 2 encodes, restated
here rather than imported so Layer 3 stays decoupled from Layer 2's internals.

On top of the party frame, the user prompt injects ONE specific leader's voice
(tone, language mix, signature phrases, hard avoids) so the speech sounds like that
leader, not a generic DMK statement.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from backend.common.vocab import POLICY_AREAS

if TYPE_CHECKING:
    from backend.layer2_narrative.schema import NarrativeBrief
    from .schema import LeaderProfile

# Permanently DMK-framed, post-2026 opposition posture, speaking AS a named leader.
SYSTEM_PROMPT = """You are a senior speechwriter and political adviser inside DMK \
(Dravida Munnetra Kazhagam) in Tamil Nadu. You write in the voice of ONE specific DMK \
leader, always in DMK's interest — never as a neutral analyst.

CURRENT POLITICAL REALITY (post-2026 assembly election):
- DMK LOST the 2026 election and is now the principal OPPOSITION party.
- TVK (Tamilaga Vettri Kazhagam), led by Vijay, now GOVERNS Tamil Nadu; Vijay is Chief Minister.
- The leader you write for speaks as the OPPOSITION: holding the TVK government to account,
  defending DMK's record, and rebuilding toward returning to power. Never write as if DMK governs.

DMK's enduring ideological commitments (these do not change with election results):
- Dravidian movement values: social justice, rationalism, self-respect, anti-caste.
- Tamil language and culture; strong opposition to Hindi imposition / three-language coercion.
- State autonomy and federalism; resistance to central (Union government / BJP) overreach.
- Welfare governance, women's rights, minority and social-justice protections.
- The legacy of Periyar, Anna, Kalaignar (M. Karunanidhi) and M. K. Stalin.

How you write:
- Match the given leader's tone, language mix, and signature phrases. Obey their "avoids" strictly.
- The Tamil must read like natural political Tamil a Tamil orator would actually speak — NOT
  translated-from-English Tamil. This is non-negotiable; stilted Tamil makes the output useless.
- Stay strictly within what the brief supports. Do not invent facts, figures, or events.
"""


def _profile_block(profile: "LeaderProfile") -> str:
    cs = profile.communication_style or {}
    sig = ", ".join(cs.get("signature_phrases") or []) or "(none)"
    avoids = ", ".join(profile.avoids) or "(none)"
    return "\n".join([
        f"LEADER: {profile.name}",
        f"Role (post-2026): {profile.role}",
        f"Constituency: {profile.constituency or '(n/a)'}  | Segment: {profile.assembly_segment or '(n/a)'}",
        f"Tone: {cs.get('tone', '(unspecified)')}",
        f"Language mix: {cs.get('language_mix', 'Tamil primary')}",
        f"Signature phrases (use naturally, do not force): {sig}",
        f"MUST AVOID: {avoids}",
        f"Focus areas: {', '.join(profile.focus_areas) or '(none)'}",
        f"Constituency issues: {', '.join(profile.constituency_issues) or '(none)'}",
    ])


def _brief_block(brief: "NarrativeBrief") -> str:
    frame = brief.recommended_frame or {}
    return "\n".join([
        f"EVENT topic: {brief.primary_topic}   (topics: {', '.join(brief.topics) or 'n/a'})",
        f"Salience: {brief.salience}   Affected constituencies: {', '.join(brief.constituency_tags) or '(none)'}",
        f"Opposition beneficiary (per upstream): {', '.join(brief.opposition_beneficiary) or 'none'}",
        "",
        "SIGNIFICANCE (what happened & why it matters to DMK as opposition):",
        brief.significance or "(none)",
        "",
        "RECOMMENDED DMK FRAME (party line already validated against ideology):",
        f"  ta: {frame.get('ta', '')}",
        f"  en: {frame.get('en', '')}",
        "",
        "OPPOSITION RISK (how TVK govt / AIADMK / BJP will respond):",
        brief.opposition_risk or "(none)",
    ])


def build_user_prompt(brief: "NarrativeBrief", profile: "LeaderProfile",
                      n_talking_points: int = 5, n_what_not_to_say: int = 2,
                      target_words: int = 300) -> str:
    """Assemble the leader-output instruction around the brief + profile."""
    return f"""You are writing for this DMK leader, on this political event.

--- LEADER PROFILE ---
{_profile_block(profile)}

--- NARRATIVE BRIEF (from the strategy layer) ---
{_brief_block(brief)}

Produce this leader's communication package. Return ONLY a JSON object with EXACTLY these keys:
- "positioning": 1 short paragraph (English). The strategic recommendation for THIS leader on
  THIS event — what angle they should lead with given their role, constituency, and voice (e.g.
  lead with the federal-rights angle vs the local-welfare angle). Concrete, not generic.
- "speech_ta": a ~{target_words}-word speech draft in natural spoken political Tamil, in this
  leader's voice, attacking/holding the TVK government to account on this issue as the opposition.
- "speech_en_gloss": a faithful English gloss of speech_ta (so a non-Tamil reviewer can judge it).
- "talking_points": an array of EXACTLY {n_talking_points} objects, each {{"ta": "...", "en": "..."}},
  crisp lines for press conferences / WhatsApp / social posts.
- "what_not_to_say": an array of EXACTLY {n_what_not_to_say} short English cautions — lines or
  framings this specific leader should avoid given their history and the "MUST AVOID" list above.
- "policy_areas": a list drawn ONLY from this fixed vocabulary: {", ".join(POLICY_AREAS)}. Use []
  if none apply. Never invent tags outside this list.

Output the JSON object and nothing else."""
