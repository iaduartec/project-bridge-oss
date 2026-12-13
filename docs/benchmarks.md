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

### Interrupted sessions and fresh clones (added for 0.1.0a6)

Two further scenarios model the failures that actually lose work:

- `interrupted_session`: the previous session died (e.g. quota) after the
  last commit. There is **no** maintained handoff file: the no-Bridge
  consumer reconstructs state from `git log --oneline -20`, `git status`,
  `git diff HEAD --stat` and `git show --stat HEAD` (4 commands). The
  Bridge consumer uses compact status plus the pending handoff (2 calls).
- `fresh_clone_no_state`: the Bridge repository is cloned on a new
  machine, where the gitignored SQLite state does not exist. Both
  consumers lose the coordination facts — Bridge does not secretly sync
  state between clones. Back up `.agents/state/` yourself if you need
  that; `bridge export` is a bounded snapshot, not a restore mechanism.

Measured 2026-12-13 with Bridge 0.1.0a6 (same script, median of 20):

| Scenario | Git-only baseline: bytes / success | Bridge: bytes / success |
| --- | --- | --- |
| Interrupted session | 287 / **no** (claim, decision and handoff all missed; would duplicate claimed work) | 1399 / yes |
| Fresh clone, no state | 287 / **no** | 1168 / **no** (state absent by design; see above) |

At this small scale the Bridge payload is larger than the git-only
payload: the difference is completeness, not brevity. Brevity appears
only against long histories (see `long_log` above), where the maintained
file grows linearly and Bridge starts from bounded compact status.
Bytes are reported as-is; no tokens or percentage savings are inferred.

## What we do not publish

No savings percentages against real agents, no user counts, no download
claims. If those numbers ever exist, they will come with scripts.
