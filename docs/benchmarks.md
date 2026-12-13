# Benchmarks (measured, reproducible)

All numbers below were measured by running the scripts in this repo.
Re-run them on your machine — they are the methodology.

## Operation latency — `benchmarks/bench.py`

Isolated temp git repo, package mode. 2026-12-13 runs:

| Operation | Maintainer machine (x86_64) | Oracle ARM64 |
| --- | --- | --- |
| init | ~2.4 ms (single run) | ~4.1 ms |
| `project_status` (median of 50) | ~5.6 ms | ~8.8 ms |
| `record_change` (median of 100) | ~4.4 ms | — |
| claim+release (median of 50) | ~3.7 ms | — |
| handoff create+accept+complete (median of 25) | ~12.3 ms | — |
| compact context size | 481 B of 2048 B budget | 505 B |
| SQLite after 100 changes | ~156 KB | — |

## Context-recovery proxy — `benchmarks/context_recovery.py`

Deterministic proxy, **not** a measured agent saving: on the same seeded
repo state (10 commits, WIP change, 1 claim, 1 change, 1 decision,
1 pending handoff), compare the bytes an agent would load to reconstruct
state:

- Without Bridge (AGENTS.md + `git log --oneline -10` + `git status --short`):
  **1714 B** (~428 est. tokens), ~3.8 ms to produce
- With Bridge (`bridge context`, byte-budgeted): **676 B** (~169 est.
  tokens), ~6.8 ms to produce

The Bridge payload is smaller *and structured* (active claims, pending
handoffs, decisions the file-based reconstruction cannot know). Real
token savings depend on client behaviour and are intentionally not
claimed beyond this proxy.

## What we do not publish

No savings percentages against real agents, no user counts, no download
claims. If those numbers ever exist, they will come with scripts.
