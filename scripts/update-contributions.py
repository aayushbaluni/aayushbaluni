"""Refresh the profile's public upstream contribution ledger."""

import json
import os
import re
import urllib.parse
import urllib.request

GITHUB_USERNAME = "aayushbaluni"
README_PATH = os.path.join(os.path.dirname(__file__), "..", "README.md")
START_MARKER = "<!-- CONTRIBUTIONS:START -->"
END_MARKER = "<!-- CONTRIBUTIONS:END -->"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
MIN_STARS = 100


def github_api(url: str) -> tuple[dict, dict]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": GITHUB_USERNAME}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode()), dict(response.headers)


def fetch_merged_prs() -> list[dict]:
    """Search public merged PRs; do not count personal or inaccessible work."""
    prs = {}
    for page in range(1, 11):
        params = urllib.parse.urlencode({
            "q": f"author:{GITHUB_USERNAME} type:pr is:merged is:public -user:{GITHUB_USERNAME}",
            "sort": "updated", "order": "desc", "per_page": 100, "page": page,
        })
        data, _ = github_api(f"https://api.github.com/search/issues?{params}")
        if data.get("incomplete_results") or data.get("total_count", 0) > 1000:
            raise RuntimeError("Incomplete GitHub search: preserving the previous README.")
        items = data.get("items", [])
        for item in items:
            repo = "/".join(item["repository_url"].split("/")[-2:])
            if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
                continue
            if repo.split("/")[0].lower() == GITHUB_USERNAME.lower():
                continue
            number = int(item["number"])
            key = (repo.lower(), number)
            prs[key] = {"repo": repo, "number": number}
        if len(items) < 100:
            break
    return list(prs.values())


def upstream_stars(repo: str) -> int:
    """Require external, public, organization-owned, non-fork upstream projects."""
    if repo.split("/")[0].lower() == GITHUB_USERNAME.lower():
        return 0
    data, _ = github_api(f"https://api.github.com/repos/{repo}")
    if (
        data.get("private")
        or data.get("visibility") != "public"
        or data.get("fork")
        or data.get("owner", {}).get("type") != "Organization"
    ):
        return 0
    return int(data.get("stargazers_count", 0))


def format_stars(count: int) -> str:
    return f"{count / 1000:.1f}k" if count >= 1000 else str(count)


def build_section(prs: list[dict]) -> str:
    groups = {}
    canonical = {}
    for pr in prs:
        repo = pr["repo"]
        key = repo.lower()
        canonical.setdefault(key, repo)
        groups.setdefault(key, set()).add(int(pr["number"]))

    included = []
    for key, numbers in groups.items():
        repo = canonical[key]
        stars = upstream_stars(repo)
        if stars >= MIN_STARS:
            included.append((repo, sorted(numbers, reverse=True), stars))
    included.sort(key=lambda entry: (-entry[2], entry[0].lower()))
    if not included:
        raise RuntimeError("No qualifying upstream repositories: preserving the previous README.")

    total_prs = sum(len(numbers) for _, numbers, _ in included)
    total_repos = len(included)
    total_stars = sum(stars for _, _, stars in included)
    lines = [
        f"**{total_prs} upstream merged pull requests · {total_repos} established open-source projects · {total_stars:,} combined repository stars.**",
        "",
        "Counts include only external, organization-owned public upstream repositories with at least 100 stars. Stars belong to the repositories, not my personal projects.",
        "",
        "<details>",
        f"<summary>View all {total_prs} merged PRs across {total_repos} upstream repositories</summary>",
        "",
        "| Upstream repository | Repo stars | Merged PRs |",
        "| --- | ---: | --- |",
    ]
    for repo, numbers, stars in included:
        url = f"https://github.com/{repo}"
        links = " · ".join(f"[#{number}]({url}/pull/{number})" for number in numbers)
        lines.append(f"| [{repo}]({url}) | {format_stars(stars)} | {links} |")
    lines.extend(["", "</details>"])
    return "\n".join(lines)


def update_readme(section: str) -> None:
    with open(README_PATH, encoding="utf-8") as file:
        readme = file.read()
    pattern = re.compile(re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER), re.DOTALL)
    if len(pattern.findall(readme)) != 1:
        raise RuntimeError("Expected exactly one generated contribution section.")
    updated = pattern.sub(lambda _: f"{START_MARKER}\n{section}\n{END_MARKER}", readme)
    if updated != readme:
        with open(README_PATH, "w", encoding="utf-8") as file:
            file.write(updated)
    print("Verified upstream contribution ledger refreshed.")


if __name__ == "__main__":
    update_readme(build_section(fetch_merged_prs()))
