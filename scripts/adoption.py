#!/usr/bin/env python3
"""Read public aggregate adoption signals; never print identities or tokens."""
from __future__ import annotations

import base64
import datetime as dt
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request

REPO = "iaduartec/project-bridge-oss"
OWNER = "iaduartec"


def github(path: str, paginate: bool = False):
    cmd = ["gh", "api", path]
    if paginate:
        cmd += ["--paginate", "--jq", ".[] | @base64"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=True)
        if paginate:
            return [json.loads(base64.b64decode(line)) for line in result.stdout.splitlines()]
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, OSError, ValueError, TypeError):
        return None


def public_json(url: str):
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "project-bridge-adoption-snapshot", "Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response), response.status
    except urllib.error.HTTPError as error:
        return None, error.code
    except (urllib.error.URLError, OSError, ValueError):
        return None, None


def actor_counts(items):
    if items is None:
        return None
    counts = {"owner": 0, "bot": 0, "external": 0, "unknown": 0}
    for item in items:
        actor = item.get("user") if "user" in item else item
        if not isinstance(actor, dict) or not actor.get("login"):
            counts["unknown"] += 1
        elif actor.get("type") == "Bot" or actor["login"].lower().endswith("[bot]"):
            counts["bot"] += 1
        elif actor["login"].lower() == OWNER:
            counts["owner"] += 1
        elif actor.get("type") == "User":
            counts["external"] += 1
        else:
            counts["unknown"] += 1
    return counts


def main():
    repo = github(f"repos/{REPO}")
    releases = github(f"repos/{REPO}/releases?per_page=100", True)
    issues = github(f"repos/{REPO}/issues?state=all&per_page=100", True)
    pulls = github(f"repos/{REPO}/pulls?state=all&per_page=100", True)
    contributors = github(f"repos/{REPO}/contributors?anon=1&per_page=100", True)
    query = urllib.parse.urlencode({"q": f'"github.com/{REPO}" in:body is:public -repo:{REPO}', "per_page": 1})
    mentions = github(f"search/issues?{query}")
    stats, stats_code = public_json("https://pypistats.org/api/packages/project-bridge-oss/recent")
    registry, registry_code = public_json("https://registry.modelcontextprotocol.io/v0.1/servers/io.github.iaduartec%2Fproject-bridge/versions/latest")
    pypi, pypi_code = public_json("https://pypi.org/pypi/project-bridge-oss/json")
    output = {
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "repository": REPO,
        "stars": repo.get("stargazers_count") if repo else None,
        "forks": repo.get("forks_count") if repo else None,
        "release_asset_downloads_all_releases": sum(asset.get("download_count", 0) for release in releases if not release.get("draft") for asset in release.get("assets", [])) if releases is not None else None,
        "pypi_downloads_recent": {k: stats.get("data", {}).get(k) for k in ("last_day", "last_week", "last_month")} if isinstance(stats, dict) and isinstance(stats.get("data"), dict) else None,
        "pypistats_http_status": stats_code,
        "issues_by_author": actor_counts([i for i in issues if "pull_request" not in i]) if issues is not None else None,
        "pull_requests_by_author": actor_counts(pulls),
        "git_contributors_by_account": actor_counts(contributors),
        "external_github_issue_pr_body_url_mentions": mentions.get("total_count") if mentions else None,
        "mentions_search_incomplete": mentions.get("incomplete_results") if mentions else None,
        "official_mcp_registry_http_status": registry_code,
        "official_mcp_registry_listed": True if registry_code == 200 and isinstance(registry, dict) else False if registry_code == 404 else None,
        "pypi_project_http_status": pypi_code,
        "pypi_project_listed": True if pypi_code == 200 and isinstance(pypi, dict) else False if pypi_code == 404 else None,
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
