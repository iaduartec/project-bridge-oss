# Project Bridge — documentation

**Switch agents. Keep context. Continue working.**

Project Bridge is a local CLI and MCP server for coding agents working in
one Git checkout. Try the alpha in a temporary project with Python 3.11+
and Git. The script simulates both agents without API keys.

```bash
git clone https://github.com/iaduartec/project-bridge-oss.git
cd project-bridge-oss
python3 examples/two_agent_handoff.py
```

[Terminal demo with simulated roles](https://raw.githubusercontent.com/iaduartec/project-bridge-oss/main/assets/handoff.gif) · [Real Codex and OpenCode review](live-handoff.md) · [PyPI](https://pypi.org/project/project-bridge-oss/)

- [Getting started](getting-started.md) — install, init, first handoff
- [Integrations](integrations.md) — Codex, OpenCode, Claude Code, Gemini CLI, AGY, generic MCP
- [Architecture](architecture.md) — engine, schema, invariants, distribution modes
- [Benchmarks](benchmarks.md) — reproducible local numbers (with methodology)
- [Troubleshooting](troubleshooting.md)
- [FAQ](faq.md)
- [Security model](security/threat-model.md) · [Privacy](security/privacy.md) ·
  [Trust boundaries](security/trust-boundaries.md)
- [Public adoption reports](adoption.md) · [Client and registry options](research/ecosystem.md)
- [Research](research/competitive-analysis.md) — landscape, positioning, naming
- [Audits](audit/oss-readiness.md) — gate states and evidence

Source: https://github.com/iaduartec/project-bridge-oss ·
License: MIT
