#!/usr/bin/env python3
"""Generate dark, monochrome profile cards as SVG files.

Outputs (in --out): stats.svg, activity.svg, langs.svg, project-<repo>.svg
Needs GH_TOKEN (the Actions GITHUB_TOKEN is enough). Use --mock to test offline.
"""
import argparse
import datetime as dt
import html
import json
import os
import random
import sys
import textwrap
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
PROJECTS = [
    "Moh4mmadNSZ/MiniBank",
    "Moh4mmadNSZ/UniFlow",
    "Moh4mmadNSZ/snaplink",
    "Tecso-Dev/sarmiz",
]
SHADES = ["#ffffff", "#d4d4d4", "#a3a3a3", "#737373", "#525252", "#3a3a3a"]

CSS = """
text{font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,'Courier New',monospace}
.k{fill:#9ca3af;font-size:13px}
.v{fill:#ffffff;font-size:13px;font-weight:700}
.t{fill:#6b7280;font-size:12px}
.h{fill:#ffffff;font-size:16px;font-weight:700}
.d{fill:#9ca3af;font-size:12px}
.row{opacity:0;animation:in .5s ease forwards}
@keyframes in{to{opacity:1}}
.draw{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 2.4s ease forwards .3s}
@keyframes draw{to{stroke-dashoffset:0}}
.fade{opacity:0;animation:in 1.2s ease forwards 1.4s}
@media (prefers-reduced-motion:reduce){*{animation:none!important;opacity:1!important;stroke-dashoffset:0!important}}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def num(n):
    return f"{int(n):,}"


def open_card(w, h, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(title)}">'
        '<defs>'
        '<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#fff" fill-opacity="0.045"/></pattern>'
        '<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        '</defs>'
        f"<style>{CSS}</style>"
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="8" fill="#000" stroke="#262626"/>'
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="8" fill="url(#scan)"/>'
        f'<line x1="1" y1="34" x2="{w-1}" y2="34" stroke="#262626"/>'
        '<circle cx="20" cy="17" r="4.5" fill="#3f3f46"/><circle cx="36" cy="17" r="4.5" fill="#52525b"/><circle cx="52" cy="17" r="4.5" fill="#71717a"/>'
        f'<text x="72" y="21" class="t">{esc(title)}</text>'
    )


CLOSE = "</svg>"


# ---------- data ----------
def gql(query, variables, token):
    req = urllib.request.Request(
        f"{API}/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-cards",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]


def rest(path, token):
    req = urllib.request.Request(
        f"{API}{path}",
        headers={
            "Authorization": f"bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-cards",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


QUERY = """
query($login:String!){
  user(login:$login){
    followers{totalCount}
    pullRequests{totalCount}
    issues{totalCount}
    repositories(ownerAffiliations:OWNER,isFork:false,first:100,privacy:PUBLIC){
      totalCount
      nodes{stargazerCount languages(first:6,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}
    }
    contributionsCollection{
      totalCommitContributions
      contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}
    }
  }
}
"""


def fetch(user, token):
    u = gql(QUERY, {"login": user}, token)["user"]
    days = [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])
    langs = {}
    stars = 0
    for repo in u["repositories"]["nodes"]:
        stars += repo["stargazerCount"]
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    projects = []
    for full in PROJECTS:
        try:
            r = rest(f"/repos/{full}", token)
            projects.append({"full": full, "name": r["name"], "desc": r.get("description"),
                             "lang": r.get("language"), "stars": r["stargazers_count"], "forks": r["forks_count"]})
        except (urllib.error.HTTPError, urllib.error.URLError, KeyError):
            projects.append({"full": full, "name": full.split("/")[1], "desc": None, "lang": None,
                             "stars": 0, "forks": 0, "missing": True})
    return {
        "followers": u["followers"]["totalCount"],
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": stars,
        "commits": u["contributionsCollection"]["totalCommitContributions"],
        "total": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "days": days,
        "langs": langs,
        "projects": projects,
    }


def mock():
    rnd = random.Random(7)
    start = dt.date.today() - dt.timedelta(days=364)
    days = [{"date": (start + dt.timedelta(days=i)).isoformat(),
             "contributionCount": max(0, int(rnd.gauss(3, 4))) if rnd.random() > 0.3 else 0} for i in range(365)]
    return {
        "followers": 12, "prs": 18, "issues": 4, "repos": 14, "stars": 9, "commits": 412,
        "total": sum(d["contributionCount"] for d in days), "days": days,
        "langs": {"Go": 52000, "Python": 31000, "Dart": 22000, "Shell": 9000, "Dockerfile": 4000, "HTML": 2500},
        "projects": [
            {"full": PROJECTS[0], "name": "MiniBank", "desc": "A small banking backend with accounts, transfers and a clean layered architecture.", "lang": "Go", "stars": 3, "forks": 0},
            {"full": PROJECTS[1], "name": "UniFlow", "desc": "Offline student registration and management desktop app built with Flutter.", "lang": "Dart", "stars": 1, "forks": 0},
            {"full": PROJECTS[2], "name": "snaplink", "desc": None, "lang": "Python", "stars": 0, "forks": 0},
            {"full": PROJECTS[3], "name": "sarmiz", "desc": "Sarmiz platform by Tecso-Dev.", "lang": "Go", "stars": 0, "forks": 0},
        ],
    }


# ---------- cards ----------
def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:
        i -= 1
    cur = 0
    while i >= 0 and counts[i] > 0:
        cur += 1
        i -= 1
    return cur, longest


def stats_svg(d):
    cur, longest = streaks(d["days"])
    active = sum(1 for x in d["days"] if x["contributionCount"] > 0)
    left = [("contributions / 12 mo", num(d["total"])), ("active days", num(active)),
            ("current streak", f"{cur} d"), ("longest streak", f"{longest} d"),
            ("commits / 12 mo", num(d["commits"]))]
    right = [("pull requests", num(d["prs"])), ("issues", num(d["issues"])),
             ("public repos", num(d["repos"])), ("stars earned", num(d["stars"])),
             ("followers", num(d["followers"]))]
    w, h = 760, 214
    out = [open_card(w, h, "~/stats $ ./contributions --year")]
    for col, rows in ((28, left), (398, right)):
        for i, (k, v) in enumerate(rows):
            y = 70 + i * 28
            delay = 0.15 * i + (0 if col == 28 else 0.08)
            out.append(f'<g class="row" style="animation-delay:{delay:.2f}s">'
                       f'<text x="{col}" y="{y}" class="k">{esc(k)}</text>'
                       f'<line x1="{col}" y1="{y+7}" x2="{col+334}" y2="{y+7}" stroke="#262626" stroke-dasharray="1 4"/>'
                       f'<text x="{col+334}" y="{y}" class="v" text-anchor="end">{esc(v)}</text></g>')
    out.append(CLOSE)
    return "".join(out)


def activity_svg(d, span=90):
    days = d["days"][-span:]
    counts = [x["contributionCount"] for x in days]
    n = len(counts)
    total, peak = sum(counts), max(counts + [1])
    w, h = 760, 236
    x0, x1, y0, y1 = 28, 732, 88, 188
    pts = [(x0 + i * (x1 - x0) / max(n - 1, 1), y1 - c / peak * (y1 - y0)) for i, c in enumerate(counts)]
    line = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    area = line + f" L{x1} {y1} L{x0} {y1} Z"
    out = [open_card(w, h, f"~/activity $ git log --since={span}.days")]
    out.append(f'<text x="28" y="62" class="k"><tspan class="v">{num(total)}</tspan> contributions in the last {span} days</text>')
    out.append(f'<text x="732" y="62" class="k" text-anchor="end">peak: {peak} / day</text>')
    for frac in (0, 0.5, 1):
        gy = y1 - frac * (y1 - y0)
        out.append(f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke="#262626" stroke-dasharray="2 5"/>')
    out.append(f'<path d="{area}" fill="url(#area)" class="fade"/>')
    out.append(f'<path d="{line}" fill="none" stroke="#ffffff" stroke-width="1.6" stroke-linejoin="round" pathLength="1" class="draw"/>')
    px, py = pts[counts.index(max(counts))]
    out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#fff" class="fade"/>')
    out.append(f'<text x="28" y="216" class="t">{esc(days[0]["date"])}</text>')
    out.append(f'<text x="732" y="216" class="t" text-anchor="end">{esc(days[-1]["date"])}</text>')
    out.append(CLOSE)
    return "".join(out)


def langs_svg(d):
    items = sorted(d["langs"].items(), key=lambda kv: kv[1], reverse=True)[:6]
    total = sum(v for _, v in sorted(d["langs"].items())) or 1
    w, h = 760, 168
    out = [open_card(w, h, "~/languages $ cloc --public-repos")]
    out.append('<clipPath id="bar"><rect x="28" y="56" width="704" height="14" rx="7"/></clipPath><g clip-path="url(#bar)">')
    x = 28.0
    for i, (name, size) in enumerate(items):
        sw = 704 * size / total
        out.append(f'<rect x="{x:.1f}" y="56" width="{sw:.1f}" height="14" fill="{SHADES[i]}"/>')
        x += sw
    out.append("</g>")
    for i, (name, size) in enumerate(items):
        cx = 28 + (i % 3) * 240
        cy = 108 + (i // 3) * 28
        out.append(f'<g class="row" style="animation-delay:{0.1*i:.1f}s"><rect x="{cx}" y="{cy-10}" width="10" height="10" rx="2" fill="{SHADES[i]}"/>'
                   f'<text x="{cx+18}" y="{cy}" class="v">{esc(name)}</text>'
                   f'<text x="{cx+18+8*len(name)+10}" y="{cy}" class="k">{size/total*100:.1f}%</text></g>')
    out.append(CLOSE)
    return "".join(out)


def project_svg(p):
    w, h = 370, 138
    out = [open_card(w, h, f"~/{p['full']}")]
    out.append(f'<text x="22" y="62" class="h">{esc(p["name"])}</text>')
    desc = p["desc"] or ("Repository details unavailable." if p.get("missing") else "No description yet.")
    lines = textwrap.wrap(desc, 48)
    if len(lines) > 2:
        lines = lines[:2]
        lines[1] = lines[1][:45].rstrip() + "..."
    for i, line in enumerate(lines):
        out.append(f'<text x="22" y="{82+i*16}" class="d">{esc(line)}</text>')
    foot = []
    if p["lang"]:
        foot.append(f'<circle cx="26" cy="120" r="4" fill="#fff"/><text x="36" y="124" class="k">{esc(p["lang"])}</text>')
    sx = 36 + 8 * len(p["lang"] or "") + 22 if p["lang"] else 22
    foot.append(f'<text x="{sx}" y="124" class="k">★ {p["stars"]}</text>')
    foot.append(f'<text x="{sx+52}" y="124" class="k">forks {p["forks"]}</text>')
    out.extend(foot)
    out.append(CLOSE)
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True)
    ap.add_argument("--out", default="dist")
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    if a.mock:
        data = mock()
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            sys.exit("GH_TOKEN is required")
        data = fetch(a.user, token)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "stats.svg").write_text(stats_svg(data), encoding="utf-8")
    (out / "activity.svg").write_text(activity_svg(data), encoding="utf-8")
    (out / "langs.svg").write_text(langs_svg(data), encoding="utf-8")
    for p in data["projects"]:
        (out / f"project-{p['name'].lower()}.svg").write_text(project_svg(p), encoding="utf-8")
    print("wrote:", ", ".join(sorted(f.name for f in out.glob("*.svg"))))


if __name__ == "__main__":
    main()
