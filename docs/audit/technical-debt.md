# Technical debt & known limitations

**Date:** 2026-12-13. Ordered by user impact.

## Inherited debt (private kit) — status in OSS

| # | Debt | OSS status |
| --- | --- | --- |
| 1 | Test suites assume installed layout; README test command fails from kit root (4 of 6 suites error). | **Fixed.** Fixtures stage via installer; all suites green from clean checkout. |
| 2 | OpenCode plugin template bypasses adapter receipts/integrity guard (template/test/doctor drift). | **Fixed.** New plugin template drives `adapter.py` with source-hash snapshot. |
| 3 | Agent set hardcoded across engine/DB CHECKs/MCP enums/doctor/status text. | **Fixed (v4).** Slug registry + Python validation; schema v4 drops agent CHECKs. |
| 4 | MCP pinned to 2024-11-05, echoed blindly. | **Fixed.** Negotiation ≤2025-11-25 + `server/discover` (2026-07-28). |
| 5 | `client_runtime_version` assumed binary == slug. | **Fixed.** `AGENT_BINARIES` map. |
| 6 | `get_handoffs` read has seen-marking write side-effect. | **Kept** (MCP semantics), documented; export bypasses it via direct DB read. |
| 7 | No retention/compaction of the ledger; unbounded growth. | **Open.** Read caps + status budget bound *context*, not storage. Roadmap: `export` + prune tooling (0.2 candidate). |
| 8 | Disabled agent = doctor FAIL (all-enabled template forced). | **Changed.** Disabled → PASS not-checked (OSS divergence, test updated). |
| 9 | Legacy identity: templates omitted `project.id` (doctor WARN forever). | **Fixed for new installs.** `init` generates a stable id. |
| 10 | `bridge.py` monolith (1,900 lines) mixes engine, config, AGY binding, CLI. | **Kept intentionally.** Splitting risks behaviour drift; package layout (`cli.py`/`installer.py` extracted) reduces pressure without rewriting the tested core. Revisit if it grows. |
| 11 | POSIX-shell assumptions in kit scripts/templates (`sh -c`, bash wrappers, `/proc` detection). | **Open.** Documented; Windows CI non-blocking; native `bridge` command configs are the fallback path. |
| 12 | No argument validation in MCP layer beyond client-enforced schemas. | **Mitigated.** Engine re-validates all security-relevant inputs; schemas are advisory UX. |

## New debt introduced by the OSS edition (honest list)

1. **Dual distribution modes** (package + kit-copy) double the template
   surface (package-mode configs generated in code vs kit template files).
   Mitigated by single-source templates for kit and code-generated package
   configs; drift risk remains — e2e staging tests cover kit mode, package
   mode covered by installer tests + doctor probes.
2. **Schema v4 table rebuild** is the riskiest migration so far (parent/
   child swap). Covered by: hand-built v3 fixture test, real private-engine
   DB migration test (manual, 2026-12-13), and the v1→v4 test in
   test_bridge. Rollback = pre-migration `.bak` file created by `connect()`.
3. **Claude/Gemini doctor checks are thinner** than Codex/OpenCode (no
   hook/operation evidence beyond MCP receipts). Clients lack equivalent
   lifecycle hooks in this design; labels stay EXPERIMENTAL.
4. `installer.uninstall` removes kit files only when content matches the
   shipped copy (safe but can leave edited kit files behind — reported,
   not silent).

## Coverage snapshot (2026-12-13)

Suites: test_bridge 57 checks · protocol 16 · doctor 13 · adapter 6 ·
agy script · e2e 20 · package 7. No coverage % tooling wired (stdlib-only
constraint); `trace` module could provide it later. Critical paths
(claims, migrations, sanitization, receipts) are the covered ones.
