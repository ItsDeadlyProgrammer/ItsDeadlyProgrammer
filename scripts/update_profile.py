#!/usr/bin/env python3
"""Regenerates the open source card (light and dark) and the recent
contributions list in README.md. Standard library only."""
import html
import json
import os
import re
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

USER = "ItsDeadlyProgrammer"
ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- contributions:start -->", "<!-- contributions:end -->"
RECENT = 5
LANGS = {".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".go": "Go", ".py": "Python",
         ".c": "C/C++", ".cpp": "C/C++", ".h": "C/C++", ".hpp": "C/C++",
         ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript"}
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
THEMES = {
    "dark": dict(panel="#0d1117", glow="#12284b", border="#264a7a", fg="#f0f3f6", muted="#8b949e", accent="#58a6ff",
                 chip="#111a29", bars=["#58a6ff", "#a371f7", "#3fb950", "#d29922", "#6e7681"]),
    "light": dict(panel="#ffffff", glow="#ddf4ff", border="#b6d4fb", fg="#1f2328", muted="#59636e", accent="#0969da",
                  chip="#ffffff", bars=["#0969da", "#8250df", "#1a7f37", "#9a6700", "#8c959f"]),
}


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-readme-updater"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request("https://api.github.com" + path, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_prs():
    query = urllib.parse.quote(f"author:{USER} -user:{USER} is:pr is:public")
    prs, page = [], 1
    while True:
        data = api(f"/search/issues?q={query}&per_page=100&page={page}")
        if data["incomplete_results"]:
            raise SystemExit("GitHub returned incomplete search results; keeping the old files.")
        for item in data["items"]:
            merged = item["pull_request"].get("merged_at")
            state = "merged" if merged else item["state"]
            prs.append(dict(repo=item["repository_url"].split("/repos/")[1], number=item["number"],
                            title=item["title"].strip(), url=item["html_url"], state=state,
                            date=merged or item["created_at"]))
        if len(prs) >= data["total_count"] or not data["items"]:
            break
        page += 1
    if not prs:
        raise SystemExit("No pull requests found; keeping the old files.")
    return prs


def language_shares(merged):
    """Share of lines added in merged pull requests, by file extension."""
    lines = Counter()
    for pr in merged:
        for f in api(f"/repos/{pr['repo']}/pulls/{pr['number']}/files?per_page=100"):
            lang = LANGS.get(os.path.splitext(f["filename"])[1].lower())
            if lang:
                lines[lang] += f["additions"]
    total = sum(lines.values()) or 1
    top = [(name, count) for name, count in lines.most_common(4) if count * 100 / total >= 0.5]
    shares = [(name, count * 100 / total) for name, count in top]
    rest = total - sum(count for _, count in top)
    if rest * 100 / total >= 0.5:
        shares.append(("Other", rest * 100 / total))
    return shares


def text(x, y, value, fill, size, font=MONO, extra=""):
    return (f'<text x="{x:.1f}" y="{y}" fill="{fill}" font-family="{font}" '
            f'font-size="{size}" {extra}>{html.escape(str(value))}</text>')


def card(theme, kpis, langs, repos):
    t = THEMES[theme]
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="860" height="220" viewBox="0 0 860 220" fill="none">',
           '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
           f'<stop offset="0" stop-color="{t["panel"]}"/><stop offset="1" stop-color="{t["glow"]}"/></linearGradient></defs>',
           f'<rect x="0.75" y="0.75" width="858.5" height="218.5" rx="12" fill="url(#bg)" stroke="{t["border"]}" stroke-width="1.2"/>',
           f'<circle cx="36" cy="28" r="3.5" fill="{t["accent"]}"/>',
           text(48, 32, "OPEN SOURCE TELEMETRY", t["muted"], 11, extra='font-weight="600" letter-spacing="1.4"'),
           text(824, 32, "AUTO-SYNCED · GITHUB", t["muted"], 10.5, extra='text-anchor="end" letter-spacing="0.8"'),
           f'<path d="M24 44H836M24 122H836" stroke="{t["border"]}"/>']
    for i, (value, label) in enumerate(kpis):
        x = 24 + i * 203
        if i:
            out.append(f'<path d="M{x} 58V110" stroke="{t["border"]}"/>')
        out.append(text(x + 16, 87, value, t["accent"] if i == 1 else t["fg"], 28, SANS, 'font-weight="700"'))
        out.append(text(x + 16, 108, label, t["muted"], 10.5, extra='letter-spacing="1.1"'))
    x, usable = 36.0, 788 - 3 * (len(langs) - 1)
    widths = [max(8, usable * pct / 100) for _, pct in langs]
    scale = usable / (sum(widths) or 1)
    legend = 36.0
    for i, ((name, pct), width) in enumerate(zip(langs, widths)):
        colour = t["bars"][i % len(t["bars"])]
        out.append(f'<rect x="{x:.1f}" y="136" width="{width * scale:.1f}" height="8" rx="3" fill="{colour}"/>')
        x += width * scale + 3
        label = f"{name} {pct:.0f}%"
        out.append(f'<circle cx="{legend + 4:.1f}" cy="161" r="3.5" fill="{colour}"/>')
        out.append(text(legend + 13, 165, label, t["muted"], 11))
        legend += len(label) * 6.7 + 30
    out.append(text(824, 165, "lines added in merged PRs", t["muted"], 10, extra='text-anchor="end"'))
    x = 36.0
    for i, repo in enumerate(repos):
        name = repo.split("/")[1]
        width = len(name) * 6.7 + 18
        left = len(repos) - i
        # keep room for the "+N more" label
        if x + width > 824 - (90 if left > 1 else 0):
            out.append(text(x + 4, 195.5, f"+{left} more", t["muted"], 11))
            break
        out.append(f'<rect x="{x:.1f}" y="180" width="{width:.1f}" height="24" rx="6" fill="{t["chip"]}" stroke="{t["border"]}"/>')
        out.append(text(x + 9, 195.5, name, t["fg"], 11))
        x += width + 8
    out.append("</svg>")
    return "\n".join(out) + "\n"


def recent_list(prs):
    lines = []
    active = sorted((p for p in prs if p["state"] != "closed"), key=lambda p: p["date"], reverse=True)
    for p in active[:RECENT]:
        title = p["title"] if len(p["title"]) <= 78 else p["title"][:77].rstrip() + "…"
        title = re.sub(r"([\\`*_\[\]<>])", r"\\\1", title).replace("@", "@​")
        lines.append(f"- [**{p['repo']}#{p['number']}**]({p['url']}) &nbsp;`{p['state']}`&nbsp; — {title}")
    return "\n".join(lines)


def main():
    prs = fetch_prs()
    merged = [p for p in prs if p["state"] == "merged"]
    stars = {repo: api(f"/repos/{repo}")["stargazers_count"] for repo in {p["repo"] for p in merged}}
    repos = sorted(stars, key=stars.get, reverse=True)
    kpis = [(len(prs), "EXTERNAL PRS"), (len(merged), "MERGED"),
            (sum(p["state"] == "open" for p in prs), "OPEN"), (len(repos), "REPOS MERGED INTO")]
    langs = language_shares(merged)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        raise SystemExit("README.md is missing the contribution markers.")
    head, tail = readme.split(START)[0], readme.split(END)[1]
    for theme in THEMES:
        (ROOT / "assets" / f"telemetry-{theme}.svg").write_text(
            card(theme, kpis, langs, repos), encoding="utf-8", newline="\n")
    (ROOT / "README.md").write_text(
        f"{head}{START}\n{recent_list(prs)}\n{END}{tail}", encoding="utf-8", newline="\n")
    print(kpis, langs)


if __name__ == "__main__":
    main()
