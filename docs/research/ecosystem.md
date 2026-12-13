# Ecosystem and discovery plan

**Checked:** 2026-12-13 · **Scope:** primary documentation and repository submission rules. Drafts below are for review; nothing was submitted.

## Product and distribution facts

- The inspected PyPI release was `project-bridge-oss` **0.1.0a4**, marked pre-release / Alpha, Python ≥3.11. PyPI shows provenance attestations. The installed command is `bridge`; start its local stdio MCP server with `bridge mcp`. [PyPI package](https://pypi.org/project/project-bridge-oss/) · [PyPI release files and provenance](https://pypi.org/project/project-bridge-oss/0.1.0a4/).
- Bridge is local-first: repo-local SQLite and stdio, no hosted endpoint, account, API key, telemetry or runtime dependency. Its MCP is the onboarding/integration surface; the competitive value remains shared cross-client claims, handoffs and status, rather than a generic tool server. Keep that distinction in listings.
- The [official MCP Registry](https://github.com/modelcontextprotocol/registry) is the high-leverage metadata route: PyPI is supported, package entries can be local stdio, and downstream directories may ingest registry records. It is in preview. An entry does not publish the package itself.

## Client surfaces and practical route

| Client | Current surface | Fit and action |
| --- | --- | --- |
| Codex | Native MCP server configuration; universal public plugin directory shared with ChatGPT; local/repo marketplaces for plugin testing and team sharing. [MCP setup](https://developers.openai.com/codex/mcp/) · [plugin distribution](https://developers.openai.com/plugins/build/plugins) | Keep the supported `bridge init --agents codex` config path first. A local plugin-marketplace package could bundle Bridge MCP config plus an onboarding skill later. No hosted MCP endpoint exists for a remote public plugin submission. |
| OpenCode | MCP configuration plus local `.opencode/plugins/`; external plugin packages may be installed from npm or paths. No first-party central plugin marketplace documented. [MCP servers](https://opencode.ai/docs/mcp-servers/) · [plugins](https://opencode.ai/docs/plugins/) | Existing MCP wiring is the simplest installation. Publish the existing OpenCode adapter as an npm plugin only if it can be maintained as an independent optional package; otherwise direct users to the tested bundled config. |
| Gemini CLI | Git/local extensions; public extension gallery auto-indexes public GitHub repos with root `gemini-extension.json` and topic `gemini-cli-extension`. [Release/listing rules](https://github.com/google-gemini/gemini-cli/blob/main/docs/extensions/releasing.md) | High-fit local-first route, but the current repository's Gemini integration is not itself a gallery-ready extension manifest. Package a thin extension that invokes the installed `bridge mcp`, then add the topic; gallery indexing can lag 24–48 hours. |
| Claude Code | Project `.mcp.json`; plugins can bundle MCP, skills, commands, hooks and agents. Third-party plugins go through the [Claude directory submission portal](https://claude.ai/directory/manage); PRs to `anthropics/claude-plugins-official` are not monitored. [Marketplace notice](https://github.com/anthropics/claude-plugins-official) | Keep the existing local MCP install path. A small plugin with local MCP config and concise onboarding is the right future submission; mention first-run trust/approval. Do not send a PR to the old official plugin repository. |

## Prioritized opportunities

1. **Official MCP Registry (local package, most leverage).** Prepare a PyPI `server.json`; first add the exact ownership marker to the public PyPI README metadata, then run `mcp-publisher validate` and confirm `uvx` launches the actual console script with `mcp` arguments. Only then authenticate and publish. Registry is preview and package-version acceptance for alpha `0.1.0a4` was not independently confirmed.
2. **Local-first list: `punkpeye/awesome-mcp-servers`.** It accepts public, installable GitHub-repository servers by PR, expects a concise objective description and appropriate category, and distinguishes remote-only servers. Submit only after checking no existing entry. [Rules](https://github.com/punkpeye/awesome-mcp-servers/blob/main/CONTRIBUTING.md).
3. **`wong2/awesome-mcp-servers` / mcpservers.org.** The README now directs maintainers to the web submission form, not GitHub PRs. Submit after Registry/publish page is ready; make clear it is local stdio and requires installing a client-side CLI. [Submission form](https://mcpservers.org/submit) · [maintainer notice](https://github.com/wong2/awesome-mcp-servers).
4. **Gemini CLI extension gallery.** A genuine extension wrapper can be discovered passively from GitHub by topic and root manifest. This has a direct audience fit, but requires building and verifying that extension first.
5. **Claude Code plugin directory/community.** Prepare an installable local plugin and submit through the active portal after validating its MCP command and trust UX.
6. **Codex universal plugin directory.** Revisit with a plugin package that adds a clear onboarding workflow; native MCP config alone is not a public directory submission. Local marketplace is useful for team-specific distribution.
7. **OpenCode plugin ecosystem.** A maintained plugin can be published to npm and installed through config, but the existing native MCP server setup already provides the core function. Lower priority until the optional adapter creates clear user value.

Avoid paid or low-signal MCP aggregators until there is evidence of relevant users. Directory counts, reach, automatic mirroring and their policies change; the sources above are the direct current rules, not a guarantee of placement.

## Submission drafts

### Official MCP Registry

See [`proposed-mcp-registry-server.json`](proposed-mcp-registry-server.json). **Conditional draft, not publish-ready:** PyPI requires the exact `mcp-name: io.github.iaduartec/project-bridge` marker in the published project README. The a4 README lacks the marker. The a5 source includes it. The draft passes the linked JSON schema. The command `uvx --from project-bridge-oss==0.1.0a4 bridge mcp` answered initialize. Before submission confirm that clients construct that executable form for a5, validate against the current publisher and inspect PyPI metadata. Registry search returned no matching entry on 2026-12-13. [PyPI ownership rule](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/package-types.mdx#pypi-packages) · [Python package schema example](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/generic-server-json.md#python-package-example).

## Verified vs. unverified

- **Verified from primary sources:** PyPI alpha/version and provenance; MCP Registry's PyPI marker and stdio package support; Gemini gallery discovery requirements; Claude third-party submission route; OpenCode npm/local plugin loading; Codex native MCP and plugin distribution surfaces.
- **Unverified:** whether publisher validation accepts `0.1.0a5`; command reconstruction for `uvx project-bridge-oss` with the `bridge mcp` entrypoint; placement/approval and real discovery traffic on any directory.
- **No external action:** no listing proposals or registry applications were submitted.

## Other discovery routes

- [Local-first directory](https://localfirstweb.vercel.app/directory) focuses on local-first software. Confirm that developer CLIs qualify. Describe offline storage and the absence of cross-device sync explicitly.
- [Terminal Index](https://github.com/hjelev/cli) is a closer CLI fit. Check category, duplicate entries and current submission instructions before proposing the terminal demo.
