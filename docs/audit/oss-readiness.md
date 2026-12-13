# OSS readiness & gate assessment

**Date:** 2026-12-13. Gates per launch brief §21. States: PASS / PARTIAL /
BLOCKED / FAIL. **No gate is marked PASS on partial evidence.**

| Gate | State | Evidence (all 2026-12-13 unless noted) |
| --- | --- | --- |
| **GATE 1 — AUDIT** | **PASS** | Full-tree inspection; `docs/audit/{architecture,security,component-inventory,technical-debt}.md`. Baseline measured: test_bridge 57/57, protocol 16/16 from kit root; other 4 suites error on assumed installed layout (documented). |
| **GATE 2 — SANITIZATION** | **PARTIAL** | Private refs limited to README prose (Oracle/`/srv`/Mission-Bridge) + one test fixture name; no secrets/credentials/IPs/DBs found (grep sweep + full read — see `security.md`). OSS tree is a fresh repo (no private history). Bandit + pip-audit executed locally 2026-12-13 (see Gate 4); gitleaks workflow configured for CI. **Remaining:** maintainer legal/IP confirmation of ownership & MIT choice; first CI gitleaks run; PyPI name re-check immediately before publish. |
| **GATE 3 — CORE** | **PARTIAL** | Engine, CLI, MCP (16 tools), installer (init/integrate/uninstall, dry-run, kit mode), schema v4 migration from v3 verified against a DB created by the private engine. **2026-12-13 interactive pass:** OpenCode VERIFIED end-to-end (`opencode run` real tool call + DB receipt). Codex discovery VERIFIED; live `codex exec` blocked by account usage limit. Claude blocked (not logged in here). Gemini blocked (no auth configured). AGY binding mechanism verified; live run blocked by quota (429, ~166 h). **Remaining:** retry Codex/Claude/Gemini/AGY live calls when account state allows (doctor receipts will confirm); OpenCode daemon-loaded/closure receipts. |
| **GATE 4 — SECURITY** | **PARTIAL** | Threat model + privacy + trust boundaries written; sanitization confirmed in code/tests; stdlib-only. **Executed:** Bandit 0 High/0 Medium in CI (2 B608 false positives triaged); pip-audit clean; **gitleaks on main: SUCCESS** (no secrets). CodeQL: SARIF upload rejected on this private repo (403, code scanning requires GHAS on private personal repos) — expected to pass when the repo goes public. **Remaining:** CodeQL green post-publication; release signing/attestations. |
| **GATE 5 — QUALITY** | **PARTIAL** | CI green 2026-12-13 on all jobs: Ubuntu 3.11/3.12/3.13, macOS 3.12, Windows 3.12 (with explicit POSIX-only skips), wheel-build smoke, bandit/pip-audit. 119 local checks. Bench: status ~5.6 ms median, handoff cycle ~12.3 ms, context 481/2048 B. macOS path-normalisation and Windows UTF-8 bugs found by CI and fixed. **Remaining:** ARM64 execution; corrupted-DB recovery drill beyond quick_check; coverage measurement. |
| **GATE 6 — OSS READY** | **PARTIAL** | LICENSE (MIT, holder iaduartec — confirmed by maintainer 2026-12-13), README EN/ES, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, SUPPORT, CHANGELOG, ROADMAP, GOVERNANCE, MAINTAINERS, CITATION.cff, templates, CI (green), Dependabot. **Repo created PRIVATE** (`iaduartec/project-bridge-oss`, 2026-12-13) and pushed; PyPI name re-checked free same day. Release workflow (`.github/workflows/release.yml`: build + checksums + GitHub Release + PyPI trusted publishing) ready. **Blocked by plan:** branch protection (403: requires GitHub Pro or public repo) and Discussions (public-only) — enable at publication; release signing. |
| **GATE 7 — RELEASE** | **PARTIAL** | Maintainer authorized progression 2026-12-13. Done: private repo created, CI/gitleaks green, tag `v0.1.0a1` pushed, **GitHub Release published** with wheel+sdist+SHA256SUMS.txt (checksums verified against downloaded assets). **PyPI blocked on one maintainer step:** register pending trusted publisher at pypi.org → project `project-bridge` → Publishing → GitHub repo `iaduartec/project-bridge-oss`, workflow `release.yml`, environment `pypi` (workflow already ran: `invalid-publisher` until registered; then re-run its failed job). No PyPI token exists in this environment, by design. Flipping the repo public (enables branch protection/Discussions/free CodeQL) remains the maintainer's call. |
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
