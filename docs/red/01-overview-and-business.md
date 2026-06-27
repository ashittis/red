# 01 — Overview & Business Purpose

## What RED is
RED is an **agentic intelligence platform for political strategy**. It is *not* a
content generator and *not* a campaign-automation toy. It is the **decision,
narrative, leadership, and intelligence operating layer** that sits underneath a
party's strategy operation — the system a strategy team uses to **think, test, and
coordinate before they act**.

The core bet: a political strategy operation already has what AI can't replicate —
field intelligence, political judgment, constituency understanding, leadership
relationships, and cultural/regional context. RED doesn't replace any of that. It
becomes the **intelligence layer that makes those existing capabilities faster,
deeper, and more coordinated**.

## The business problem it solves
A modern party drowns in political information — dozens of news outlets (Tamil +
English), social chatter, opposition moves, policy shifts — and must respond in
**hours**, ideologically consistent, leader-specific, and tested against opposition
attack. Today that takes multiple teams several days and is done by disconnected
people. RED compresses that to **minutes**, as one coordinated, ideology-checked
process.

| Capability | Without RED | With RED |
|---|---|---|
| Read the political world | Many analysts, slow, partial | Layer 1 ingests + DMK-tags news continuously |
| "What does this event mean for us?" | Consultants, days | Layer 2 produces a DMK-framed brief in minutes |
| "What should *this* leader say?" | Generic talking points | Layer 3 generates leader-specific speech + tactics |
| "What are voters actually saying?" | No team can process the volume | Layer 4 tracks sentiment + emerging spikes |
| "Is this on-message ideologically?" | Human gut-check, inconsistent | Layer 0 validates every output against 75 yrs of doctrine |

## Who uses it
A **single strategy team** (internal tool). One shared access token gates a
**war-room dashboard**. The strategist stays the decision-maker; RED provides more
context, more simulation, more institutional memory, and more leverage.

## Why DMK specifically (the moat)
DMK has **75+ years of documented ideology** — Dravidian-movement philosophy,
Periyar's rationalism, Annadurai, Kalaignar's corpus, M.K. Stalin's governance
record. That corpus is extraordinary and *trainable* in a way a generic party's
never could be. RED's **Layer 0 (Ideology Engine)** is built on it — the competitive
moat that makes every recommendation ideologically consistent.

Two hard, DMK-specific requirements shape the whole system:
- **Tamil-primary, bilingual.** Speeches, news, and voter sentiment are mostly in
  Tamil. Every layer handles Tamil as a first-class language, not an afterthought.
- **Constituency-level granularity.** What matters in one constituency differs from
  another. Leader profiles and enrichment carry constituency tags.

## The operating model
```
Traditional:  Research → Consultants → Campaign → Execution

RED-enabled:  Research → RED intelligence layer → Strategy team
              → Leader decisions → Execution → Continuous learning
```

## Status in one line
**Layer 0 is complete and validated** (11,913 ideology positions, 20/20 acceptance).
**Layers 1–3 are built end-to-end.** **Layer 4 ingests social posts; its sentiment +
spike analysis are deferred stubs.** A **FastAPI backend + React war-room UI** tie it
together. See [09 — Operations & Status](09-operations-and-status.md) for the precise
built-vs-deferred breakdown.
