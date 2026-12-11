#!/usr/bin/env python3
"""
Zero-dependency live telemetry updater for suhas-init GitHub profile.
Runs on GitHub Actions every 6 hours and on push/dispatch.
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

USERNAME = os.environ.get("PROFILE_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "suhas-init"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
SVG_PATH = "assets/terminal-hero.svg"
README_PATH = "README.md"


def gh_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-bot",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def replace_marker(content: str, tag: str, value: str) -> str:
    pattern = rf"(<!-- {tag} -->)(.*?)(<!-- /{tag} -->)"
    return re.sub(pattern, lambda m: f"{m.group(1)}{value}{m.group(3)}", content, flags=re.S)


def main():
    user = gh_get(f"https://api.github.com/users/{USERNAME}")
    repos = gh_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed")
    events = gh_get(f"https://api.github.com/users/{USERNAME}/events/public?per_page=30")

    public_repos = user.get("public_repos", 0)
    followers = user.get("followers", 0)
    total_stars = sum(r.get("stargazers_count", 0) for r in repos if not r.get("fork"))

    lang_counts = {}
    for r in repos:
        if r.get("fork"):
            continue
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    top_langs = [k for k, _ in sorted(lang_counts.items(), key=lambda x: -x[1])[:6]]
    langs_str = " · ".join(top_langs) if top_langs else "Python · C · TypeScript · Bash · Kotlin"

    last_push_str = "Active on GitHub"
    recent_lines = []
    seen = set()

    for ev in events:
        etype = ev.get("type", "")
        repo_name = ev.get("repo", {}).get("name", "")
        created = ev.get("created_at", "")[:10]
        short_repo = repo_name.split("/")[-1] if "/" in repo_name else repo_name

        if short_repo.lower() == USERNAME.lower():
            continue

        line = None
        if etype == "PushEvent":
            commits = ev.get("payload", {}).get("commits", [])
            msg = commits[-1].get("message", "").splitlines()[0] if commits else "pushed code updates"
            msg = msg[:68] + ("…" if len(msg) > 68 else "")
            if last_push_str == "Active on GitHub":
                last_push_str = f"{short_repo} ({created}) — {msg[:38]}"
            line = f"- `[{created}]` Pushed to [**{repo_name}**](https://github.com/{repo_name}) — *{msg}*"
        elif etype == "CreateEvent":
            ref_type = ev.get("payload", {}).get("ref_type", "repository")
            line = f"- `[{created}]` Created {ref_type} in [**{repo_name}**](https://github.com/{repo_name})"
        elif etype == "PullRequestEvent":
            action = ev.get("payload", {}).get("action", "updated")
            pr = ev.get("payload", {}).get("pull_request", {})
            title = pr.get("title", "pull request")[:65]
            url = pr.get("html_url", f"https://github.com/{repo_name}")
            line = f"- `[{created}]` {action.capitalize()} PR in [**{repo_name}**]({url}) — *{title}*"
        elif etype == "ReleaseEvent":
            rel = ev.get("payload", {}).get("release", {})
            tag = rel.get("tag_name", "release")
            line = f"- `[{created}]` Released `{tag}` on [**{repo_name}**](https://github.com/{repo_name})"

        if line and line not in seen:
            seen.add(line)
            recent_lines.append(line)
        if len(recent_lines) >= 5:
            break

    if not recent_lines:
        for r in repos:
            if r.get("name", "").lower() == USERNAME.lower():
                continue
            pushed = (r.get("pushed_at") or "")[:10]
            desc = (r.get("description") or "Active systems build")[:72]
            recent_lines.append(
                f"- `[{pushed}]` Updated [**{r['full_name']}**]({r['html_url']}) — *{desc}*"
            )
            if last_push_str == "Active on GitHub":
                last_push_str = f"{r['name']} ({pushed})"
            if len(recent_lines) >= 5:
                break

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    repos_str = f"{public_repos} public repos  ·  {total_stars} stars  ·  {followers} followers"

    if os.path.exists(SVG_PATH):
        with open(SVG_PATH, "r", encoding="utf-8") as f:
            svg = f.read()
        svg = replace_marker(svg, "LIVE_REPOS", xml_escape(repos_str))
        svg = replace_marker(svg, "LIVE_PUSH", xml_escape(last_push_str))
        svg = replace_marker(svg, "LIVE_LANGS", xml_escape(langs_str))
        svg = replace_marker(svg, "LIVE_UPDATED", xml_escape(f"{now_utc}  (auto-synced)"))
        with open(SVG_PATH, "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"Updated {SVG_PATH}")

    if os.path.exists(README_PATH):
        with open(README_PATH, "r", encoding="utf-8") as f:
            readme = f.read()
        activity_block = "\n".join(recent_lines) + f"\n\n<sub>Last synced automatically: `{now_utc}`</sub>"
        pattern = r"(<!-- LIVE_ACTIVITY:START -->)(.*?)(<!-- LIVE_ACTIVITY:END -->)"
        new_readme = re.sub(
            pattern,
            lambda m: f"{m.group(1)}\n{activity_block}\n{m.group(3)}",
            readme,
            flags=re.S,
        )
        with open(README_PATH, "w", encoding="utf-8") as f:
            f.write(new_readme)
        print(f"Updated {README_PATH}")


if __name__ == "__main__":
    main()
