# Codex for Open Source — application dossier (draft, do not submit yet)

**Prepared:** 2026-12-13 · **Status:** DRAFT — submission blocked on public
release + real usage evidence (see "Evidence pending").

## Program facts (official, fetched 2026-12-13)

Sources: https://openai.com/form/codex-for-oss/ ·
https://developers.openai.com/codex/codex-for-oss ·
https://developers.openai.com/codex/codex-for-oss-terms

- **Who:** primary/core maintainers of active public OSS projects;
  "meaningful usage, broad adoption, or clear importance to the software
  ecosystem"; evidence of active maintenance (PR review, issue triage,
  releases). Borderline projects are explicitly invited to apply anyway.
- **Form requirements:** public GitHub profile + public repo URL, ChatGPT
  account email, maintainer role (primary/core). Rolling review; selected
  applicants notified by email. No published numeric thresholds (stars,
  downloads, age), deadlines, or credit amounts.
- **Benefits (discretionary):** 6 months ChatGPT Pro incl. Codex;
  conditional/case-by-case Codex Security access for core maintainers with
  write access; API credits via the Codex Open Source Fund for PR review /
  maintainer automation / release workflows. (A separate still-live fund
  page mentions grants "up to $25,000" under a $1M initiative; the current
  Terms do not guarantee amounts — treat as unverified for this program.)
- **Obligations:** accurate information; benefits personal/non-transferable;
  no scanning repos you don't own/have permission to review; don't submit
  confidential material (OpenAI assumes no confidentiality duty); OpenAI may
  modify/discontinue the program or criteria at any time.

## Project statement (draft answers, evidence-based)

**Maintainer:** iaduartec — primary maintainer (repository owner).
**Repo (once public):** https://github.com/iaduartec/project-bridge-oss
**License:** MIT.

**Problem.** Developers running several AI coding agents (Codex, OpenCode,
Claude Code, Gemini CLI/Antigravity) on one repository lose context at
every switch: each agent re-derives project state, may duplicate or
overwrite another's work, and patched-together handoffs depend on replaying
chat history with one vendor. Verified gap: official docs for all four
clients offer static instructions and in-vendor subagents, but no
vendor-neutral same-repo claims/handoffs/ledger (research:
`docs/research/competitive-analysis.md`, 2026-12-13).

**What Project Bridge is.** A local-first, stdlib-only Python tool
(SQLite, MCP stdio server with 16 deterministic tools, CLI) providing:
compact shared status, TTL task claims with conflict detection, structured
cross-agent handoffs, and a change/decision ledger. Git remains authority
for code; Bridge stores coordination metadata only. No daemon, cloud,
telemetry, or API keys required.

**Codex integration (verified).** Project `.codex/config.toml` registers
`bridge mcp`; verified 2026-12-13 that `codex mcp get project-bridge`
(dedicated CODEX_HOME with the project trusted) discovers the enabled
stdio server exactly as configured, and `bridge doctor`'s backend probe
(initialize/tools-list/project_status) passes against it. SessionStart/
Stop hooks ship for context injection and change snapshots.

**How Codex would be used (maintainer workflows):**
reviewing PRs against the ledger, triaging issues, extending/validating
agent integrations, security review of the MCP surface, cross-platform
compatibility testing, dependency review (currently zero runtime deps).

## Facts vs targets vs pending (strict separation)

**Confirmed facts**
- Private predecessor operated in production use by the maintainer;
  119 automated checks pass from a clean checkout (list in CHANGELOG).
- SQLite schema migration v1–v4 verified against a database created by
  the previous engine version.
- Reproducible local benchmarks published (`benchmarks/bench.py`).
- PyPI name `project-bridge` unoccupied at check date (2026-12-13).
- Codex config discovery verified as above.

**Verified metrics:** none external yet. Zero public users/downloads —
this section intentionally blank until Gate 7 ships.

**Targets (not results):** first external users, integration verifications
with interactive clients, issue/PR activity from non-maintainers.

**Evidence pending before submission**
1. Public repo + at least one tagged release with checksums.
2. Real interactive-client receipts (`bridge doctor` operation PASS lines
   for Codex at minimum).
3. Some external usage signal (installs, issues, contributions) — or apply
   under the "important role in the ecosystem" borderline clause with an
   honest explanation and no inflated numbers.
4. Security posture artefacts from first CI runs (Bandit/CodeQL clean).

## Submission checklist (when eligible)

- [ ] Repo public; GitHub profile public.
- [ ] Role: Primary maintainer.
- [ ] Only public information in the application (Terms §7).
- [ ] Re-fetch program terms on the day of submission (they may change).

## Evidence update — 0.1.0a6 (2026-12-13, maintainer statement)

Status note: the application has already been submitted; this section
records newer public evidence for the maintainer's tracking file. It is
not a re-submission. No new external-usage numbers are claimed.

- **OpenCode integration (real clients):** package and kit modes both
  verified end-to-end with OpenCode 2.5.1 against isolated installs and
  a decoy older `bridge` first on the service PATH. `bridge doctor`
  reached 14 PASS in each mode: configuration, backend probe, MCP and
  plugin loaded in the daemon, MCP operation receipt, and idle closure
  receipt — all minted by the installation selected at `init` time via
  gitignored per-machine resolution files. Prior to a6, plugin loading
  in package mode failed for uv/pipx-isolated installs; that is fixed.
- **Codex integration (real client):** Codex CLI 0.177.4 discovery,
  live MCP tool call, and SessionStart/Stop hook receipts verified in
  an isolated temporary CODEX_HOME. Hooks now route through the
  lifecycle adapter and mint receipts (previously they recorded changes
  without crediting operations). With a divergent PATH, doctor credits
  the pinned hooks, refuses the mixed-version MCP receipt, and warns
  (`codex.install-consistency`); with an aligned PATH doctor reached
  14 PASS. Interactive `/hooks` trust approval remains a human step by
  design and was not bypassed in any persistent configuration.
- **Upgrade safety:** a5→a6 upgrade simulated with tasks, a handoff and
  the SQLite ledger preserved; re-init updates pristine managed files
  and reports edited ones as conflicts. uv/pipx/pip upgrade commands
  (with prerelease flags) are documented in `docs/getting-started.md`.
- **Security/CI:** zero runtime dependencies maintained; Bandit clean
  at CI thresholds; CodeQL/Gitleaks/Bandit/pip-audit run on the release
  PR. Multi-platform CI includes Linux (3.11–3.13), Windows, macOS and
  Linux ARM64.
- **Distribution:** PyPI `project-bridge-oss` via Trusted Publishing
  (OIDC, no stored tokens); MCP Registry publication for
  `io.github.iaduartec/project-bridge` automated via GitHub OIDC in
  `.github/workflows/publish-mcp.yml`. Publication verified effective
  for 0.1.0a6 on 2026-12-13: PyPI latest is 0.1.0a6, the GitHub release
  is published as a prerelease with checksums, the registry entry is
  `active`/`isLatest`, and the reconstructed `uvx` command negotiated
  MCP, listed 16 tools and answered `project_status`. Real a5→a6
  upgrades were exercised via isolated uv tool, pipx and pip installs
  with tasks/handoffs/SQLite ledger preserved.
- **Adoption tracking:** weekly public snapshot
  (`.github/workflows/adoption.yml`) and weekly audit workflow remain
  in place; no social publication made by automation.
- **Beta-readiness evidence (2026-12-13):** clean-install first run
  (cold pip install of the published a6 wheel, init, first shared
  claim+handoff, uninstall) completed in about a second of local
  operations on WSL; a real Oracle ARM64 machine (aarch64) clean-installed
  a6 and passed init/doctor/MCP checks in an isolated directory.
  `benchmarks/context_recovery.py` now also measures an interrupted-session
  recovery (git-only reconstruction misses claim, decision and handoff;
  Bridge recovers all three) and documents the honest counter-case: a
  fresh clone without the gitignored state loses coordination facts by
  design. Adoption snapshot same day: 1 star, 0 forks, 30 cumulative
  release-asset downloads, no external issues/PRs yet — reported as-is,
  with automated downloads not counted as users.
