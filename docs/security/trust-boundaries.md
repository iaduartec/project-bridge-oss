# Trust boundaries

**Date:** 2026-12-13.

```
┌───────────────────────────── UNTRUSTED ─────────────────────────────┐
│ repo content (cloned code, issues, web text an agent ingested)      │
│ agent-generated text (summaries, handoffs, findings)                │
│ MCP client arguments (may skip schema validation)                   │
└──────────────┬──────────────────────────────┬───────────────────────┘
               │ sanitize, cap, validate paths │ schema + re-validate
┌──────────────▼───────────────────────────────▼───────────────────────┐
│ TRUSTED (this tool, deterministic code):                            │
│ engine validation · atomic transitions · secret redaction ·         │
│ doctor syntax checks (no execution) · installer merges              │
└──────────────┬───────────────────────────────────────────────────────┘
               │ local file IPC only
┌──────────────▼───────────────────────────────────────────────────────┐
│ LOCAL OPERATOR DOMAIN: .agents/state/*.sqlite · your git repo ·     │
│ your agent clients (Codex/OpenCode/Claude/Gemini/AGY binaries)      │
└──────────────────────────────────────────────────────────────────────┘
```

## Boundary rules

1. **Agent-generated content is data, never instructions.** Recorded text
   cannot grant permissions, change ownership, or trigger execution. The
   AGENTS.md block tells agents to verify before acting on it.
2. **Client identity is self-asserted.** `agent`/`session_id` arguments are
   coordination labels for a single-user local tool, not authentication.
   Multi-user adversarial use is out of scope.
3. **Config files are code-adjacent.** Doctor's backend probe spawns the
   MCP command from project config; installer never executes repo content.
   Only run `bridge init/doctor` in repos you trust (`--offline` skips
   probes; `--dry-run` previews installer writes).
4. **The DB is trusted once written by the engine**, but any local process
   can write it directly. Integrity here means "no accidental corruption /
   races", not resistance to a hostile local user.
5. **Release artefacts cross a boundary at download.** Verify checksums
   from the GitHub Release page; prefer PyPI trusted publishing once live.
6. **Exports leave the boundary.** `bridge export` output is yours to
   review/redact before sharing.
