# Security audit — private kit → OSS edition

**Date:** 2026-12-13. Scope: private repo `iaduartec/project-bridge`
(1 commit, 33 files) plus the new OSS tree. Method: full source read,
targeted greps, test-suite behaviour (secret/path/concurrency cases).

## Sanitization scan of the private repo (Gate 2 evidence)

Pattern sweep over all tracked files for: Oracle/`/srv/`/Duartec/
Mission-Bridge refs, Tailscale/IP literals, `/home/<user>` paths, Windows
paths, `sk-…`/`ghp_…` tokens, PEM headers, password/api_key assignments,
SQLite/log/state artefacts.

**Findings (complete):**

| Hit | Location | Class |
| --- | --- | --- |
| "Oracle", `/srv/apps/project-bridge`, "Mission-Bridge" provenance, WSL/Oracle procedure | `README.md` (private) | Private-infra references — **excluded** from OSS (fresh README written). |
| `mission-bridge` string | `test_agy.py` expected AGY project name | Fixture name tied to a private project. OSS test stages a temp workspace with that dir name purely as a fixture — no provenance/data. Acceptable; flagged here. |
| Word "secret/token/password…" in regexes, tests, docs | engine/tests | Defensive code & test fixtures (fake `api_key=supersecret` must be filtered — asserted by tests). Not real secrets. |

**Not found:** credentials, tokens, keys, certificates, internal IPs,
Tailscale config, personal absolute paths, customer data, DB files, logs,
chat/session data. Dependency licences: none (stdlib only; no vendored code).

Manual review of the full tree (4,800 lines) found no other
publish-blocking material. OSS tree re-grepped after adaptations: only the
intentional `mission-bridge` test-fixture name remains.

## Code-level security review (engine)

Strengths (verified in source + tests):
- Secret-shaped value redaction on every stored field; secret-bearing
  scope/finding paths rejected; size caps everywhere (status budget,
  4 KiB handoff summaries, 64 KiB CLI call payload, 256 KiB hook stdin).
- Path validation resolves symlinks and confines to repo root; adapter
  pins writes to its own workspace (inherited env root cannot redirect).
- Atomic claims/transitions (`BEGIN IMMEDIATE` + status-guarded UPDATEs);
  stable-session ownership for claim/release/update (legacy agent-only
  callers cannot claim).
- MCP: no shell/filesystem tools; strict schemas; 16 KB output cap;
  errors as `isError` text, host never crashed; probes cannot mint receipts.
- Installer: never overwrites user config/state; backups before writes;
  marker conflicts left untouched.
- No network imports in engine/server (test asserts), no telemetry, no
  subprocess except git + client `--version`/discovery probes in doctor.

Residual risks (documented, accepted for alpha):
1. **Prompt-injection via shared records**: handoff/change text from one
   agent is shown to others. Mitigation is policy+instructions (treat as
   untrusted data; hooks inject status as context). No technical sandbox
   exists — see threat model.
2. **Agent impersonation**: identity is env/argument-asserted; any local
   process can claim to be any agent. IDs are coordination labels, not
   authentication. Documented trust boundary (single-user local tool).
3. **Doctor probes execute configured commands** from project config files:
   running `bridge doctor` in an untrusted cloned repo can execute its
   MCP command strings. Same class as opening the repo in an agent.
   Mitigation guidance added to troubleshooting.
4. `sh -c` MCP/hook snippets (kit mode) rely on POSIX shell; injection via
   crafted repo paths is limited by git-top-level resolution.
5. Unbounded ledger growth (storage exhaustion over years) — retention debt.
6. Windows path handling in templates unvalidated (CI non-blocking).

## OSS additions

- CI: bandit (`-ll`), pip-audit, CodeQL, Dependabot (pip + actions).
- `SECURITY.md` with private reporting; threat model/privacy/trust-boundary
  docs under `docs/security/`.
- Gitleaks-compatible layout (no config committed; recommended as a
  pre-publish manual step — see Gate 2 notes in oss-readiness).

## Verdict

No publish-blocking secrets or unsafe components. One template-level
integrity bug (OpenCode plugin receipt bypass) found and fixed. Residual
risks are inherent to a local coordination tool and are documented rather
than hidden.

## Pre-publication audit addendum (2026-12-13, launch Phase A)

Scope beyond the initial sweep (not only gitleaks):
- Git refs/history: 5 commits, 1 branch, tag `v0.1.0a1`; full-history
  pattern scan for token/key material — clean.
- Actions logs (CI + release runs): no unmasked token patterns.
- Wheel contents listed file-by-file: package + templates + dist-info
  only. Sdist: package, README, pyproject, LICENSE, tests (public-safe).
  Artefact grep for private markers — clean.
- Expanded tracked-file sweep (IPs, emails, personal/internal paths,
  hostnames): only fictional `example.invalid`/`example.com` fixture
  emails in tests/benchmarks/examples.
- Hostile-record live check: traversal scope (`../../etc/passwd`)
  rejected; secret-shaped value in handoff summary redacted on storage;
  hostile instruction text stored as inert data (no execution path).
- Imports in `src/`: Python stdlib only (`tomllib`, `sqlite3`, …);
  plugin template imports `node:` builtins only. No third-party code
  or licences to honour beyond MIT (ours).
- Examples/benchmarks use exclusively fictional data and temp repos.
Verdict: no publish-blocking findings. Residual risks remain as
documented in the threat model.
