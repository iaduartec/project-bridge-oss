# OSS readiness & gate assessment

**Date:** 2026-12-13. Gates per launch brief §21. States: PASS / PARTIAL /
BLOCKED / FAIL. **No gate is marked PASS on partial evidence.**

| Gate | State | Evidence (all 2026-12-13 unless noted) |
| --- | --- | --- |
| **GATE 1 — AUDIT** | **PASS** | Full-tree inspection; `docs/audit/{architecture,security,component-inventory,technical-debt}.md`. Baseline measured: test_bridge 57/57, protocol 16/16 from kit root; other 4 suites error on assumed installed layout (documented). |
| **GATE 2 — SANITIZATION** | **PARTIAL** | Private refs limited to README prose (Oracle/`/srv`/Mission-Bridge) + one test fixture name; no secrets/credentials/IPs/DBs found (grep sweep + full read — see `security.md`). OSS tree is a fresh repo (no private history). Bandit + pip-audit executed locally 2026-12-13 (see Gate 4); gitleaks workflow configured for CI. **Remaining:** maintainer legal/IP confirmation of ownership & MIT choice; first CI gitleaks run; PyPI name re-check immediately before publish. |
| **GATE 3 — CORE** | **PARTIAL** | Engine, CLI, MCP (16 tools), installer (init/integrate/uninstall, dry-run, kit mode), schema v4 migration from v3 verified against a DB created by the private engine. Integrations: Codex discovery VERIFIED with trusted project; Claude/Gemini/OpenCode/AGY EXPERIMENTAL (backend probes pass; interactive client flows pending operator trust/daemon). **Remaining:** real interactive Codex/OpenCode/Claude tool-call receipts; AGY bound-workspace receipt. |
| **GATE 4 — SECURITY** | **PARTIAL** | Threat model + privacy + trust boundaries written; sanitization confirmed in code/tests; stdlib-only (no supply-chain surface beyond build tooling). **Executed locally 2026-12-13:** Bandit `-ll` → 0 High / 0 Medium after triaging 2 B608 false positives (literal-fragment WHERE + bound params; `# nosec B608` with justification); pip-audit on the project venv → "No known vulnerabilities found". CI adds bandit/pip-audit/CodeQL/gitleaks/Dependabot. **Remaining:** first CI CodeQL/gitleaks runs; release signing/attestations. |
| **GATE 5 — QUALITY** | **PARTIAL** | All suites green from clean checkout: bridge 57, protocol 16, doctor 13, adapter 6, agy, e2e 20, package 7 (119 checks). Bench: init ~2.4 ms, status ~5.6 ms median, handoff cycle ~12.3 ms, context 481/2048 B, SQLite 156 KB/100 changes. **Remaining:** Windows/macOS/ARM64 execution (CI configured, non-blocking); corrupted-DB recovery drill beyond quick_check; coverage measurement. |
| **GATE 6 — OSS READY** | **PARTIAL** | LICENSE (MIT), README EN/ES, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, SUPPORT, CHANGELOG, ROADMAP, GOVERNANCE, MAINTAINERS, CITATION.cff, issue/PR templates, labels guidance, CI, Dependabot. **Remaining:** branch protection + Discussions enablement (GitHub settings, maintainer action); release process dry-run (build wheel → clean venv install — CI job defined, first run pending); maintainer confirmation of MIT holder line. |
| **GATE 7 — RELEASE** | **BLOCKED** | Requires explicit maintainer authorization (public repo creation, licence acceptance, PyPI upload). Artefacts ready to build once authorized. |
| **GATE 8 — COMMUNITY** | **BLOCKED** | Depends on Gate 7. Launch material drafted in `market-positioning.md`; nothing posted anywhere (by policy). |
| **GATE 9 — CODEX APPLICATION** | **PARTIAL** | Dossier drafted from verified facts (`docs/programs/codex-for-oss-application.md`). Official criteria checked 2026-12-13. Submitting requires public repo + real maintenance history — **not yet eligible in spirit** (no public usage evidence). Do not submit until Gate 7 + real adoption signals exist. |

## Shortest path from here (maintainer checklist)

1. Confirm licence holder + MIT choice; confirm repo name
   `iaduartec/project-bridge-oss` and PyPI `project-bridge` availability.
2. Create the GitHub repo (private first), import this tree (single clean
   commit), enable branch protection + Dependabot + private vuln reporting.
3. First CI run: clear bandit/pip-audit/CodeQL findings; run gitleaks once.
4. Interactive verification pass: trusted Codex session tool call, OpenCode
   daemon load, Claude `.mcp.json` approval, Gemini folder trust — collect
   doctor PASS receipts; upgrade labels where earned.
5. Cut `v0.1.0a1`: build wheel/sdist, checksums, GitHub Release, PyPI via
   trusted publishing (OIDC). Smoke-install from the published artefact.
6. Announce per `market-positioning.md` channels (one community at a time,
   following each community's rules). Revisit Codex-for-OSS after real
   external usage exists.

## What was deliberately NOT done

- No public repo, PyPI upload, or external account created (Gate 7).
- No metrics invented: no stars/downloads/users claimed anywhere.
- Private repo untouched (verified: clean `git status` at end of session;
  engine used read-only to create the v3 migration test DB).
- No agent-impersonation/`--yes` shortcuts around trust prompts in
  verification (Codex trust, Claude approval, Gemini folder trust were
  exercised via their official mechanisms or honestly reported pending).
