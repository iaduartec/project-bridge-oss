# Governance

Project Bridge is currently maintained by its original author
(`iaduartec`) as a single-maintainer project. Decisions are made in the
open (issues, pull requests, this file) rather than in private channels.

## Roles

- **Maintainer:** merges code, cuts releases, owns security response and
  release signing/upload credentials.
- **Contributors:** anyone with merged changes. Repeated, high-quality
  contributions may lead to an invitation to become a maintainer.

## Decision process

1. Lazy consensus for small changes: PR open ≥ 2 days with no objection and
   CI green may be merged by the maintainer.
2. Larger changes (schema, security model, new integrations, dependencies)
   need an issue first describing motivation, compatibility impact, and
   verification plan.
3. Maintainer has final say where consensus is absent; rationale is recorded
   in the issue/PR.

## Releases

- Semantic versioning (pre-1.0 semantics documented in `CHANGELOG.md`).
- Releases are tagged from `main`, built in CI, and published with checksums.
- No release is published with known critical vulnerabilities or failing CI.

## Trademark / naming

"Project Bridge" is the project name. No endorsement by OpenAI, Anthropic,
Google, or other agent vendors is implied by integration support.
