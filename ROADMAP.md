# Roadmap

Project Bridge is pre-1.0. This roadmap reflects evidence so far (Dec 2026)
and will be revised with user feedback. Nothing below is a promise; items
move up only with a clear user need and a small implementation.

## Now — 0.1.x alphas/betas

- Keep the published PyPI alpha (`project-bridge-oss`) and GitHub Releases
  aligned. Check prerelease flags, checksums and install instructions.
- Harden integrations to VERIFIED status with real clients:
  Codex (trusted-project flow), OpenCode (daemon-loaded checks), Claude Code
  (`.mcp.json` approval flow), Gemini CLI / Antigravity transition watch.
- Windows validation pass (WSL/Git Bash `sh -c` wrappers are the known
  constraint; a native `bridge`-command path exists in configs).

## Next — 0.2 / 0.3 (feedback-driven candidates)

- Worktree-aware coordination views (claims already record branch/worktree).
- Context compaction controls (per-section budgets in `bridge.json`).
- Import/export round-trip tooling (`bridge export` exists; import TBD).
- More agent integrations only when requested and verifiable (custom slugs
  already work for handoffs without code changes).

## Later — only with demand

- Optional local read-only web dashboard.
- Optional distributed sync (explicitly non-essential; local-first core stays).
- Plugin/extension API stabilisation.

## Explicit non-goals

- Replacing Git, owning code state, or running agents autonomously.
- Mandatory daemon, cloud account, telemetry, or API keys for local use.
- Storing prompts, transcripts, or file contents.
