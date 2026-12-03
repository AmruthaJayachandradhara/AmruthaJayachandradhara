"""Rebuilds the "System design daily" stats block in README.md.

Reads the public System-Design repo (file tree + commit dates) through the
GitHub API and rewrites everything between the SD-STATS markers.

Convention in the System-Design repo: one folder per category (names below),
one .md file per solved problem. README.md files are ignored.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

OWNER = "AmruthaJayachandradhara"
REPO = "System-Design"
TZ = ZoneInfo("America/Los_Angeles")

# folder name -> (label, planned total, topics blurb)
CATEGORIES = {
    "fundamentals": ("Fundamentals", 8, "scaling, caching, CAP, sharding, queues"),
    "building-blocks": ("Building blocks", 6, "load balancer, rate limiter, KV store"),
    "classic-designs": ("Classic designs", 10, "URL shortener, news feed, chat, video"),
    "ai-data-systems": ("AI / data systems", 6, "RAG at scale, feature store, data pipeline"),
}

START, END = "<!-- SD-STATS:START -->", "<!-- SD-STATS:END -->"


def api(path):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "sd-stats"},
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_counts():
    counts = {k: 0 for k in CATEGORIES}
    try:
        tree = api(f"/repos/{OWNER}/{REPO}/git/trees/HEAD?recursive=1")["tree"]
    except urllib.error.HTTPError as e:  # empty repo -> 409
        if e.code == 409:
            return counts
        raise
    for item in tree:
        if item["type"] != "blob":
            continue
        parts = item["path"].split("/")
        if len(parts) >= 2 and parts[0] in counts:
            if parts[-1].lower().endswith(".md") and parts[-1].lower() != "readme.md":
                counts[parts[0]] += 1
    return counts


def fetch_days():
    days, page = set(), 1
    while page <= 10:
        try:
            commits = api(f"/repos/{OWNER}/{REPO}/commits?per_page=100&page={page}")
        except urllib.error.HTTPError as e:
            if e.code == 409:  # empty repo
                break
            raise
        if not commits:
            break
        for c in commits:
            ts = c["commit"]["author"]["date"].replace("Z", "+00:00")
            days.add(datetime.fromisoformat(ts).astimezone(TZ).date())
        page += 1
    return days


def streaks(days, today):
    if not days:
        return 0, 0
    cur, d = 0, today if today in days else today - timedelta(days=1)
    while d in days:
        cur += 1
        d -= timedelta(days=1)
    longest = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        longest = max(longest, run)
        prev = d
    return cur, longest


def bar(done, total, width):
    filled = round(width * done / total) if total else 0
    return "█" * filled + "░" * (width - filled)


def badge(label, value, color):
    q = lambda s: urllib.parse.quote(s, safe="").replace("-", "--")
    return (
        f'  <img src="https://img.shields.io/badge/{q(label)}-{q(value)}-{color}'
        f'?style=for-the-badge&labelColor=0d1117" alt="{label}"/>'
    )


def render(counts, days, today):
    total = sum(t for _, t, _ in CATEGORIES.values())
    solved = sum(min(counts[k], CATEGORIES[k][1]) for k in CATEGORIES)
    cur, longest = streaks(days, today)
    last = max(days).strftime("%b %d, %Y") if days else "—"
    pct = round(100 * solved / total) if total else 0

    rows = [f"Progress    {bar(solved, total, 20)}  {pct:>3}%   ({solved} / {total})", ""]
    for k, (label, t, blurb) in CATEGORIES.items():
        n = min(counts[k], t)
        rows.append(f"{label:<19} {bar(n, t, 10)}  {n:>2} / {t:<2}  {blurb}")

    return "\n".join(
        [
            '<p align="center">',
            badge("Solved", f"{solved} / {total}", "2EA043"),
            badge("Current streak", f"{cur} days", "F78166"),
            badge("Longest streak", f"{longest} days", "58A6FF"),
            badge("Last practiced", last, "8B949E"),
            "</p>",
            "",
            "```text",
            *rows,
            "```",
        ]
    )


def main():
    today = datetime.now(TZ).date()
    block = render(fetch_counts(), fetch_days(), today)
    with open("README.md", encoding="utf-8") as f:
        text = f.read()
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pattern.search(text):
        sys.exit("SD-STATS markers not found in README.md")
    new = pattern.sub(lambda _: f"{START}\n{block}\n{END}", text)
    if new != text:
        with open("README.md", "w", encoding="utf-8") as f:
            f.write(new)
        print("README updated")
    else:
        print("No change")


if __name__ == "__main__":
    main()
