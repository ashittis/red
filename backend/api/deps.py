"""Per-request SQLite connection dependencies — one generator per layer store.

Each yields a connection from the layer's own `store.connect()` (which already resolves
the db path from settings.yaml and sets a Row factory) and closes it after the request.
`init_db` is called so a first-ever request against an empty data dir doesn't 500 on a
missing table.
"""
from __future__ import annotations

from backend.layer1_ingestion import store as l1_store
from backend.layer2_narrative import store as l2_store
from backend.layer3_leader import store as l3_store
from backend.layer4_social import store as l4_store
from backend.layer5_copilot import store as l5_store


def _conn(store):
    conn = store.connect()
    try:
        store.init_db(conn)
        yield conn
    finally:
        conn.close()


def briefs_conn():
    yield from _conn(l2_store)


def leaders_conn():
    yield from _conn(l3_store)


def ingestion_conn():
    yield from _conn(l1_store)


def social_conn():
    yield from _conn(l4_store)


def copilot_conn():
    yield from _conn(l5_store)
