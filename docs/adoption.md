# Public adoption snapshot

`.github/workflows/adoption.yml` runs weekly on Monday at 08:13 UTC and can be
run manually. It writes one aggregate JSON snapshot to the job summary and an
artifact retained for 90 days. It does not create issues or pull requests. The
schedule requires the workflow to be on the repository's default branch.
Run `python3 scripts/adoption.py` locally with authenticated `gh` to reproduce
it. It reads public sources only; identities and credentials are not emitted.

## Definitions and sources

- Stars and forks: current GitHub repository counts. Release downloads: sum of
  GitHub release **asset** download counts across published releases, including
  prereleases; excludes generated source archives and PyPI downloads.
- PyPI downloads: [PyPI Stats recent API](https://pypistats.org/api/) day,
  week and month totals when available. An HTTP 404 or other failure means
  unavailable, not zero. Automated installs can contribute to these counts.
- Issues and pull requests: all states, classified by author per item, not
  unique people. Git contributors: accounts in GitHub's contributors endpoint,
  not issue authors or distinct humans. Owner is the repository owner account;
  bots are GitHub Bot accounts or `[bot]` logins; other GitHub User accounts
  are external; unidentifiable, anonymous and other account types are unknown.
  This rule cannot identify every automated account or owner-controlled account.
- Mentions: GitHub search count of public issues and pull requests outside this
  repository with the exact repository URL in the body. It misses other URLs,
  titles, comments, discussions, code and non-GitHub sites. Search indexing and
  incomplete results can limit this signal; it is not unique projects or users.
- Directories: exact [official MCP Registry API](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.iaduartec%2Fproject-bridge/versions/latest)
  record and [PyPI project](https://pypi.org/project/project-bridge-oss/).
  A 404 is reported as absent; other failures are unknown. Presence does not
  imply use, and other directories are not checked.

GitHub calls use `gh api` with pagination where needed. Failures are reported as
`null`, not zero. Search and API visibility, rate limits, deletions, caching and
GitHub's contributor attribution can affect results. Counts are snapshots, not
unique users or evidence of active use. The artifact contains aggregates only.
