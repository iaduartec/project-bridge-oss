# Threat model — multi-agent coordination tool

**Date:** 2026-12-13. Scope: Project Bridge (engine, MCP server, CLI,
installer, doctor, adapters) on a single-user workstation, multiple local
agent clients sharing one git repo.

## Assets

- Integrity of the coordination ledger (claims, handoffs, decisions).
- Confidentiality of anything an agent records (should be metadata only,
  but summaries are free text).
- Availability of the working repo (no destructive writes by Bridge).
- Trust placed by one agent in records written by another.

## Actors

- **Malicious/curious local process** running as the same user (can read/
  write the SQLite file directly — out of scope to prevent; Bridge is not a
  sandbox).
- **Compromised or prompt-injected agent**: an agent that has ingested
  hostile repo content and acts on stored records.
- **Malicious repository**: a cloned repo carrying Bridge configs/hooks
  crafted to execute commands when an agent/doctor runs them.
- **Supply chain**: build tooling compromise at release time.

## Threats & mitigations

| Threat | Mitigation in Bridge | Residual |
| --- | --- | --- |
| Stored prompt injection: handoff/change text instructs next agent to exfiltrate/override | Content treated as data; sanitization (secrets redacted, size caps); status injection framed as project state, AGENTS.md block instructs verification | **Medium.** A determined injection in a summary can still influence a compliant agent. Users must review handoffs like code reviews. |
| Agent impersonation (false `from_agent`/claim owner) | Stable session IDs required for claims; recipient-only handoff transitions | **Medium.** Identity is self-asserted locally; no auth. Suitable for single-user, not adversarial multi-user. |
| Command injection via recorded fields | No recorded field is ever executed; doctor validates hook commands with `sh -n` instead of running them; MCP exposes no shell tool | Low (doctor probe executes *configured MCP commands* — see malicious-repo row). |
| Path traversal / symlink escape via scope, paths, findings | `safe_repo_path` resolves symlinks, confines to repo root, rejects `..`/absolute/drive paths; secret paths rejected after resolution | Low. |
| Secret leakage into ledger | Regex redaction of secret-shaped values + assignments; secret-path rejection; list items dropped when secret-shaped | Medium-low: free-text paraphrases of secrets can't be detected. Guidance: never paste secrets into summaries. |
| Malicious repo config (doctor/installer execution) | Installer merges incrementally, never executes repo content; doctor `-n` syntax-checks hooks without running | **Medium.** Doctor's MCP backend probe *does* spawn the configured MCP command. Run doctor only in repos you trust; `--offline` avoids probes. |
| Concurrent-write corruption / double-claim races | WAL + busy_timeout; `BEGIN IMMEDIATE` transactions; status-guarded UPDATEs; unique partial indexes for dedup | Low (tested under ThreadPoolExecutor stress). |
| SQLite corruption (crash/power loss) | WAL, transactional DDL, pre-migration backups; doctor `quick_check` + write/rollback probe | Low-medium: recovery = restore `.bak` / re-export; engine surfaces errors instead of silent corruption. |
| Storage exhaustion via unbounded ledger | Read caps; compact-status byte budget | **Medium (slow).** Retention/pruning is manual today. |
| Malicious update / compromised release | Reproducible-ish builds (setuptools from source), checksums planned for GitHub Releases, PyPI trusted publishing (OIDC) planned; runtime deps: none | Medium until signing/attestations land (Gate 6/7). |
| Cross-project data bleed | DB path derived from target repo root; adapter pins its own workspace; MCP server ROOT fixed at startup | Low. Inherited `PROJECT_BRIDGE_ROOT` is honoured by CLI/MCP (explicit operator env) but ignored by lifecycle adapter. |
| Privilege escalation via hooks | Hooks run as the user, bounded payloads, timeouts in client configs; adapter never persists hook payloads | Low. |

## Security invariants (tested)

1. A handoff can only be accepted/completed by its recipient; cancelled
   only by a participant; terminal states are final.
2. A claim can only be renewed/released/updated by its owning session.
3. Secret-shaped strings never round-trip through the API unchanged.
4. Out-of-repo and secret-bearing paths are rejected in scopes/findings.
5. Probe/test-harness invocations never mint operation receipts.
6. No network APIs are imported by engine/server (test-enforced).

## Out of scope

Malicious local user with write access to the repo (they own the DB and the
code anyway); compromised agent binaries; OS-level sandboxing.
