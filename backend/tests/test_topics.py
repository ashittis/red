"""Topic normalization: free-form topics collapse onto canonical ontology ids."""
from backend.layer0_ideology.topics import canonical_ids, normalize_topic


def test_exact_id_matches():
    topic, matched = normalize_topic("state_autonomy")
    assert matched and topic == "state_autonomy"


def test_alias_collapses_to_canonical():
    # 'federalism' / 'centre_state_relations' are aliases of state_autonomy
    assert normalize_topic("federalism") == ("state_autonomy", True)
    assert normalize_topic("centre_state_relations") == ("state_autonomy", True)


def test_free_form_variants_from_real_extraction():
    # what the live manifesto extraction actually produced
    assert normalize_topic("governance_philosophy") == ("governance", True)
    assert normalize_topic("electoral_reform") == ("electoral_reform", True)
    assert normalize_topic("secularism") == ("secularism", True)


def test_name_and_spacing_normalized():
    assert normalize_topic("Language Policy") == ("language_policy", True)
    assert normalize_topic("  State  Autonomy ") == ("state_autonomy", True)


def test_unmapped_topic_is_kept_as_slug_not_discarded():
    topic, matched = normalize_topic("Some Brand New Topic")
    assert not matched
    assert topic == "some_brand_new_topic"


def test_all_canonical_ids_self_normalize():
    for cid in canonical_ids():
        assert normalize_topic(cid) == (cid, True)
