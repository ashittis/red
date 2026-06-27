"""Offline fetcher tests — the X cost circuit-breaker (pure + end-to-end via a temp
db), graceful degradation when creds are absent, and the store round-trip.

The breaker is the safety-critical piece (pay-per-use reads cost money), so it is
tested at the configured ceiling BEFORE any real fetch. Real-platform fetches are
covered by the `integration` test below (needs provisioned API keys); the default
`pytest` run skips it (pytest.ini: addopts = -m "not integration").
"""
from __future__ import annotations

import pytest

from backend.layer4_social import store
from backend.layer4_social.fetchers.x_fetcher import (
    XFetcher,
    billing_period,
    within_budget,
)
from backend.layer4_social.schema import SocialPost, make_post_id


# --------------------------------------------------------------------------- #
# X circuit-breaker — pure decision
# --------------------------------------------------------------------------- #

def test_within_budget_pure():
    assert within_budget(0, 100) is True
    assert within_budget(99, 100) is True
    assert within_budget(100, 100) is False   # at ceiling -> blocked
    assert within_budget(101, 100) is False
    assert within_budget(0, 0) is False        # no budget -> fail-safe blocked
    assert within_budget(5, -1) is False


def test_billing_period_format():
    import datetime as _dt
    assert billing_period(_dt.datetime(2026, 6, 24, tzinfo=_dt.timezone.utc)) == "2026-06"


# --------------------------------------------------------------------------- #
# Store-backed counter + breaker halting end-to-end (temp db, no network)
# --------------------------------------------------------------------------- #

@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point the Layer 4 store at a throwaway sqlite file."""
    db = tmp_path / "social.db"
    monkeypatch.setattr(store, "db_path", lambda: db)
    conn = store.connect()
    store.init_db(conn)
    yield conn
    conn.close()


def test_read_counter_roundtrip(temp_db):
    period = "2026-06"
    assert store.get_period_reads(temp_db, period) == 0
    assert store.incr_reads(temp_db, period, 40) == 40
    assert store.incr_reads(temp_db, period, 10) == 50
    assert store.get_period_reads(temp_db, period) == 50
    # a different period is tallied separately
    assert store.get_period_reads(temp_db, "2026-07") == 0


def test_x_breaker_halts_fetch_at_ceiling(tmp_path, monkeypatch):
    """With reads already at the configured ceiling, fetch() must refuse and return []
    WITHOUT importing/calling the X client."""
    db = tmp_path / "social.db"
    monkeypatch.setattr(store, "db_path", lambda: db)
    # tiny ceiling so we can trip it deterministically, independent of settings.yaml
    monkeypatch.setattr(
        "backend.layer4_social.fetchers.x_fetcher.settings",
        lambda: {"layer4": {"x": {"monthly_read_ceiling": 3, "max_results_per_query": 100},
                            "fetch": {"max_items_per_source": 50}}},
    )
    monkeypatch.setenv("X_BEARER_TOKEN", "dummy-not-used")

    # seed the counter at the ceiling for the current period
    conn = store.connect()
    store.init_db(conn)
    store.incr_reads(conn, billing_period(), 3)
    conn.close()

    fetcher = XFetcher({"id": "twitter_x", "name": "X", "platform": "x",
                        "language": "mixed", "queries": ["DMK"]})
    # If the breaker leaked through to the real client this would raise (no tweepy auth);
    # instead it must short-circuit to [].
    assert fetcher.fetch() == []


def test_x_fetch_no_token_degrades(monkeypatch):
    monkeypatch.delenv("X_BEARER_TOKEN", raising=False)
    fetcher = XFetcher({"id": "twitter_x", "name": "X", "platform": "x",
                        "language": "mixed", "queries": ["DMK"]})
    assert fetcher.fetch() == []


def test_youtube_fetch_no_key_degrades(monkeypatch):
    from backend.layer4_social.fetchers.youtube_fetcher import YouTubeFetcher
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    f = YouTubeFetcher({"id": "ktv_youtube", "name": "KTV", "platform": "youtube",
                        "language": "ta", "channel_id": "UC_x"})
    assert f.fetch() == []


def test_reddit_fetch_no_creds_degrades(monkeypatch):
    from backend.layer4_social.fetchers.reddit_fetcher import RedditFetcher
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    f = RedditFetcher({"id": "reddit_tamilnadu", "name": "r/tn", "platform": "reddit",
                       "language": "mixed", "subreddit": "tamilnadu"})
    assert f.fetch() == []


# --------------------------------------------------------------------------- #
# Store round-trip for a SocialPost (idempotency + JSON columns)
# --------------------------------------------------------------------------- #

def test_post_store_roundtrip_and_idempotency(temp_db):
    p = SocialPost(
        id=make_post_id("reddit", "com:xyz"), source_type="reddit", source_id="com:xyz",
        source_name="r/tamilnadu", raw_text="hello", raw_language="en",
        fetched_at="2026-06-24T00:00:00+00:00", related_topic_tags=["governance"],
    )
    assert store.seen(temp_db, p.id) is False
    store.upsert_post(temp_db, p)
    assert store.seen(temp_db, p.id) is True
    back = store.get_post(temp_db, p.id)
    assert back.related_topic_tags == ["governance"]
    assert back.to_dict() == p.to_dict()
    # idempotent re-store doesn't duplicate
    store.upsert_post(temp_db, p)
    assert len(store.load_posts(temp_db, source_type="reddit")) == 1


# --------------------------------------------------------------------------- #
# Integration — real platform fetch (needs provisioned keys)
# --------------------------------------------------------------------------- #

@pytest.mark.integration
def test_youtube_returns_real_posts():
    """Real YouTube Data API: must return real SocialPost objects, not mocks.
    Requires YOUTUBE_API_KEY + a valid channel_id in config/sources.yaml."""
    from backend.layer4_social import sources
    from backend.layer4_social.fetchers import fetcher_for
    src = sources.get_source("ktv_youtube")
    posts = fetcher_for(src).fetch()
    assert posts, "expected at least one post from the live channel"
    assert all(isinstance(p, SocialPost) and p.source_type == "youtube" for p in posts)
