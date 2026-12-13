# Contributing

Thanks for considering a contribution. Project Bridge is deliberately small:
stdlib-only Python, one SQLite file, no daemon, no cloud. Changes that keep
that shape are much easier to merge than changes that grow it.

## Ground rules

1. **Deterministic first.** Prefer plain code over model calls. Bridge must
   work fully offline with no API keys.
2. **No new runtime dependencies** without maintainer agreement (CI uses
   none; keep it that way).
3. **Git stays authoritative.** Bridge stores coordination metadata only —
   never file contents, prompts, secrets, or chat transcripts.
4. **Backwards compatibility.** Existing `.agents/state/` databases and
   kit-installed projects must keep working. Schema changes need a migration
   plus tests (current: schema v4).
5. **Evidence over claims.** Integration support is labelled VERIFIED only
   when exercised with the real client; otherwise EXPERIMENTAL or PLANNED.

## Development setup

```bash
git clone https://github.com/iaduartec/project-bridge-oss
cd project-bridge-oss
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
bridge version
```

Requirements: Python ≥ 3.11, git. Node.js is only needed for the OpenCode
plugin adapter tests.

## Running the tests

```bash
python tests/test_bridge.py
python -m unittest tests.test_protocol tests.test_doctor tests.test_adapter tests.test_package
python tests/test_agy.py
python tests/test_coordination_e2e.py
python benchmarks/bench.py --json   # smoke + local numbers
```

All suites must pass. New behaviour needs a test in the suite that matches
its layer (engine / protocol / doctor / adapter / package).

## Trying it in a scratch repo

```bash
mkdir /tmp/pb-demo && cd /tmp/pb-demo && git init
echo x > README.md && git add -A && git -c user.name=T -c user.email=t@t.t commit -qm init
bridge init . --agents codex,opencode,claude-code,gemini-cli
bridge status && bridge doctor
```

## Pull requests

- Small, focused commits; conventional commit messages (`feat:`, `fix:`,
  `docs:`, `test:`, `refactor:`, `chore:`).
- Fill in the PR template: what, verification, compatibility, security.
- Docs in the same PR when behaviour or configuration changes.

## Good first issues

Labelled `good first issue` / `help wanted` in the tracker. Real, bounded
tasks only — integration verification reports and documentation fixes are
especially welcome. See `docs/integrations.md` for what "verified" means.

By contributing you agree your contributions are licensed under the MIT
license (see `LICENSE`) and follow the [Code of Conduct](CODE_OF_CONDUCT.md).
