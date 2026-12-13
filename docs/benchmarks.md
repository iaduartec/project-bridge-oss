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

## Scripted context recovery — `benchmarks/context_recovery.py`

Three independently seeded pairs of temporary repositories contain the same
work in progress, claim, decision and pending handoff. The scenarios add either
nothing (short handoff), 200 unrelated history entries (long log), or three
unrelated active claims. The baseline uses a plain handoff file and has no
Bridge artifacts; the other repository stores the same coordination facts in
Bridge. Setup and maintenance costs are excluded. Both consumers must identify
the target claim and owner, the decision, and the handoff recipient, task and
summary. Exact checks report whether this scripted recovery succeeds.

Measured locally on 2026-12-13 with Bridge 0.1.0a4; each time is the median of
20 warm repetitions. Bytes are the sum of all returned payloads per recovery.

| Scenario | Plain file: bytes / ms / reads | Bridge: bytes / ms / calls | Success, both |
| --- | --- | --- | --- |
| Short handoff | 118 / 0.016 / 1 | 1277 / 8.850 / 2 | yes |
| Long log | 11808 / 0.018 / 1 | 1493 / 9.012 / 2 | yes |
| Competing claims | 202 / 0.016 / 1 | 2600 / 15.089 / 3 | yes |

Bridge starts with compact status, then fetches the pending handoff details.
For competing claims it also fetches full status because the older target
claim is absent from the compact output. Claim creation timestamps are fixed
in that fixture to make the ordering reproducible. The baseline reads its
complete handoff file. Counts are calls made by the scripted consumer, not
internal filesystem or Git operations. The claim check feeds a scripted policy
that would avoid duplicate work in all six cases; no actual duplicate work was
measured. Recovering the handoff details is the continuity check here.

Run `python3 benchmarks/context_recovery.py --json` for detailed results. No
model was called, and neither tokens nor real agent time, quality, or savings
were measured. This is scripted text and structured-data matching, not an
agent completing a development task. Payload size depends on paths and state,
and timings on machine and cache. The baseline is one maintained file, not a
representation of every project.

## What we do not publish

No savings percentages against real agents, no user counts, no download
claims. If those numbers ever exist, they will come with scripts.
