# RED — System Documentation

**RED** is an agentic AI **operating system for political strategy**, built for the
DMK (Dravida Munnetra Kazhagam) in Tamil Nadu. It turns the raw flow of political
information — news, events, social chatter — into **coordinated, ideology-consistent
strategic action**, without replacing the human strategist at the centre.

This folder documents **what RED actually is and how it works today** — grounded in
the running code, not the aspirational pitch.

## Read in this order

| # | Doc | What it covers |
|---|---|---|
| 01 | [Overview & Business Purpose](01-overview-and-business.md) | What RED is, who uses it, the value, the one-line pitch |
| 02 | [Architecture](02-architecture.md) | The 5-layer stack, data flow, cross-layer contracts, tech stack |
| 03 | [Layer 0 — Ideology Engine](03-layer0-ideology.md) | The always-on DMK ideology validator (the moat) |
| 04 | [Layer 1 — Ingestion Engine](04-layer1-ingestion.md) | News → DMK-tagged intelligence |
| 05 | [Layer 2 — Narrative Engine](05-layer2-narrative.md) | Events → DMK strategic briefs |
| 06 | [Layer 3 — Leader Engine](06-layer3-leader.md) | Briefs → per-leader speeches & talking points |
| 07 | [Layer 4 — Social Intelligence](07-layer4-social.md) | Voter sentiment & emerging-narrative spikes |
| 08 | [API & War-Room UI](08-api-and-frontend.md) | FastAPI backend + React dashboard |
| 09 | [Operations & Current Status](09-operations-and-status.md) | How to run it, what's built vs deferred |

## The system in one diagram

```
        ┌──────────────────────────────────────────────────────────┐
        │  WAR-ROOM UI (React)  ◀──▶  API (FastAPI, bearer auth)     │
        └──────────────────────────────────────────────────────────┘
                                     │
   Layer 4  Social Intelligence  ─ voter sentiment & spikes ─┐
   Layer 3  Leader Engine        ─ per-MLA speech + tactics  │  every layer
   Layer 2  Narrative Engine     ─ event → DMK brief         │  validates through
   Layer 1  Ingestion Engine     ─ news → DMK-tagged context │  Layer 0
   Layer 0  Ideology Engine      ─ DMK's documented doctrine ◀┘  (ideology_check)
```

## Current political reality encoded in the system
RED is built for the **post-2026** Tamil Nadu landscape: **DMK is in OPPOSITION**;
**TVK (Vijay) governs** as the administration. Every generative prompt (Layers 2 & 3)
reasons from DMK's opposition posture — holding the TVK government to account and
rebuilding toward the next election. AIADMK and BJP remain the conventional rivals.

## One-line pitch
> RED is an agentic political operating system — ideology, ingestion, narrative,
> leadership, and social-intelligence engines working together to convert political
> information into coordinated strategic action, helping a party think faster, test
> deeper, and decide better without replacing the strategist.
