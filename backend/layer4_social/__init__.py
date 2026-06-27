"""RED Layer 4 — Social Intelligence Engine.

Reads social content (YouTube / X / Reddit) about DMK, its leaders, and the topics
Layers 1-3 already track; aggregates Tamil voter sentiment; detects volume/narrative
spikes; and exposes that signal back to Layers 2-3.

THIS PHASE builds only the quota-independent data-acquisition spine (fetch -> store ->
manifest). Two-pass sentiment, spike detection, and the feedback path are deferred —
see config/settings.yaml `layer4` and pipeline.py for the stubbed seams.
"""
