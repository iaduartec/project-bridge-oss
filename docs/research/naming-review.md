# Naming review — "Project Bridge" / `project-bridge`

**Date checked:** 2026-12-13.

## PyPI availability (verified)

- `GET https://pypi.org/pypi/project-bridge/json` → 404 Not Found
- `GET https://pypi.org/pypi/project_bridge/json` → 404 Not Found
- `GET https://pypi.org/simple/project-bridge/` → 404 Not Found

Interpretation: the normalized name `project-bridge` is unoccupied on PyPI
as of the check date. Availability at release time is not guaranteed by
this check; claim promptly at publish (trusted publishing via OIDC planned).

## GitHub collisions (verified)

Exact-name repositories (case-insensitive `project-bridge`/`projectbridge`)
found via GitHub REST search (tokenized; exact-name census is a lower bound):

- **github.com/AlwynCodes/project-bridge** — "portable, structured memory
  for a software project… switch between AI assistants" — **direct semantic
  collision** with our premise.
- github.com/keros68/ProjectBridge — ChatGPT↔local Codex connector.
- github.com/akuligowski9/project-bridge — skill-gap analysis.
- github.com/evolvus-team/Project-BRIDGE — private-backend gateway.
- github.com/Jescad29/project-bridge, MRGRawlinson/ProjectBridge,
  AureliusIvan/project-bridge ("Project Bridge Context"), djtran/ProjectBridge.

Unrelated "Project Bridge" web presences: projectbridge.io (Leanscape lean
prototyping), projectbridge.com (ProjectBridge Technologies),
projectbridge.online (research community BRIDGE).

## Risk assessment

- **PyPI:** low risk today; act before release.
- **GitHub discoverability/confusion:** medium-high. The proposed repo
  `iaduartec/project-bridge-oss` is distinct as a full slug, but search
  results will mix competitors. Mitigations: PyPI name ownership, README
  disambiguation (first screen), consistent tagline, checking the
  AlwynCodes project's actual scope before launch (may be complementary or
  a nomination for collaboration rather than conflict — not investigated
  beyond its description).
- **Trademark:** no legal advice taken; "Project Bridge" is descriptive.
  Maintainer should confirm no conflicting registered marks in target
  jurisdictions before marketing use. This review is not legal advice.

## Recommendation

Keep product name **Project Bridge**, distribution `project-bridge` (PyPI),
repo `iaduartec/project-bridge-oss`. Re-check PyPI immediately before
publishing; if taken by then, fall back to `project-bridge-oss` on PyPI.

## Resolution (2026-12-13)

PyPI rejected `project-bridge` uploads (400, pending-publisher name mismatch) even though the name returns 404. Distribution renamed to `project-bridge-oss` (this fallback, anticipated above); 0.1.0a3 published successfully via trusted publishing. Brand/module/CLI unchanged.
