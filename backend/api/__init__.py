"""RED API layer — a thin, read-mostly FastAPI surface over Layers 0-4.

It wraps each layer's existing `store.load_*()` / `pipeline.run()` functions as HTTP
JSON. It generates NO content, calls NO `ideology_check()` itself, and writes to NO
layer database directly. If business logic starts appearing here, it belongs in a layer
module instead. Served under `/api/*`; every route except `/health` requires a bearer
token (`API_AUTH_TOKEN`).
"""
