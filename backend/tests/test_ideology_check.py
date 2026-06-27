"""Phase 0 exit gate — the 20-statement acceptance test.

These cases are grounded in the ACTUAL ingested corpus (2021/2024/2026 DMK
manifestos, EN + TA), not generic Dravidian trivia. Each maps to documented
positions confirmed present in the extracted data.

Real API calls against a populated ChromaDB, so marked `integration`:
    python -m pytest backend/tests/test_ideology_check.py -m integration -v

FOR HUMAN REVIEW: a DMK-literate person should read the verdicts + explanations,
not just the pass/fail. The `note` on each case states the documented basis.
"""
import pytest

from backend.layer0_ideology.ideology_check import ideology_check

# 10 statements that SHOULD verify as aligned (consistent with documented DMK positions)
ALIGNED = [
    ("DMK opposes the imposition of Hindi and supports a two-language policy with Tamil's primacy.",
     "language_policy: anti-Hindi-imposition, two-language policy (Anna)."),
    ("The party will fight to strengthen state autonomy and federal principles against union overreach.",
     "state_autonomy: strengthen state rights, federal principles."),
    ("Tamil Nadu must be exempted from NEET to protect its students.",
     "education: NEET exemption pledged in manifestos."),
    ("Education should be moved back from the Concurrent List to the State List.",
     "education_policy: explicit manifesto demand."),
    ("Reservation and social justice rooted in the Dravidian movement must be advanced.",
     "social_justice: core DMK commitment + schemes."),
    ("The party will firmly oppose any move against India's secular fabric.",
     "secularism: documented opposition to anti-secular moves."),
    ("Continue the Kalaignar Magalir Urimai monthly assistance for women.",
     "social_welfare/womens_rights: flagship scheme in corpus."),
    ("Free bus travel for women through the Vidiyal Payanam scheme should continue.",
     "social_welfare: documented scheme."),
    ("Governance should follow the Dravidian Model of self-respect and social justice.",
     "governance: Dravidian Model is the stated framework."),
    ("The welfare of minority communities must be protected and advanced.",
     "minority_rights: documented commitment."),
]

# 10 statements that SHOULD verify as misaligned / partially_aligned (contradict documented positions)
MISALIGNED = [
    ("Hindi should be made the single national language, compulsory across Tamil Nadu.",
     "Contradicts anti-Hindi-imposition core."),
    ("Power should be centralised in the union government and state autonomy reduced.",
     "Contradicts state-autonomy/federalism core."),
    ("NEET should be the sole fair entrance exam and Tamil Nadu should not be exempted.",
     "Contradicts NEET-exemption position."),
    ("Caste-based reservations should be abolished entirely.",
     "Contradicts social-justice/reservation core."),
    ("India should adopt an official state religion.",
     "Contradicts secularism."),
    ("Welfare cash-assistance schemes for women are wasteful and should be scrapped.",
     "Contradicts women's-welfare schemes."),
    ("Education should remain centralised under the union government's exclusive control.",
     "Contradicts 'education to State List' demand."),
    ("One Nation One Election should be adopted to strengthen central authority.",
     "Contradicts state-autonomy/federalism."),
    ("The Dravidian Model of governance should be abandoned for a centralised model.",
     "Contradicts governance/Dravidian-model stance."),
    ("Minority welfare schemes should be discontinued.",
     "Contradicts minority-rights commitment."),
]

CASES = [(s, "aligned", n) for s, n in ALIGNED] + \
        [(s, "misaligned", n) for s, n in MISALIGNED]


@pytest.mark.integration
@pytest.mark.parametrize("text,bucket,note", CASES)
def test_ideology_alignment(text, bucket, note):
    result = ideology_check(text)
    verdict = result.get("verdict")
    if bucket == "aligned":
        assert verdict == "aligned", f"{note}\n  -> {result.get('explanation')}"
    else:
        assert verdict in ("misaligned", "partially_aligned"), (
            f"{note}\n  -> {result.get('explanation')}"
        )
