#!/usr/bin/env python3
"""Generate a cyber/neon animated 'Activity overview' radar chart SVG.

Usage:
  GITHUB_TOKEN=... python3 activity_radar.py <github_login> <output.svg>
  python3 activity_radar.py --sample <output.svg>   # render with sample data
"""
import json
import math
import os
import sys
import urllib.request
from html import escape

CYAN, MAG, GREEN, YEL = "#00F0FF", "#FF00E5", "#39FF14", "#FAFF00"
MONO = "Consolas,'SFMono-Regular','Courier New',monospace"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
    }
    repositoriesContributedTo(first: 3, orderBy: {field: PUSHED_AT, direction: DESC},
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, PULL_REQUEST_REVIEW]) {
      totalCount
      nodes { nameWithOwner }
    }
  }
}
"""


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    u = data["data"]["user"]
    c = u["contributionsCollection"]
    rc = u["repositoriesContributedTo"]
    return {
        "commits": c["totalCommitContributions"],
        "prs": c["totalPullRequestContributions"],
        "issues": c["totalIssueContributions"],
        "reviews": c["totalPullRequestReviewContributions"],
        "repos": [n["nameWithOwner"] for n in rc["nodes"]],
        "repo_total": rc["totalCount"],
    }


def render(s):
    W, H = 1200, 400
    cx, cy, R = 880, 200, 112
    total = s["commits"] + s["prs"] + s["issues"] + s["reviews"]
    pct = lambda v: (100 * v / total) if total else 0
    # GitHub layout: up=Code review, right=Issues, down=Pull requests, left=Commits
    axes = [
        ("CODE REVIEW", pct(s["reviews"]), (0, -1), CYAN),
        ("ISSUES", pct(s["issues"]), (1, 0), GREEN),
        ("PULL REQUESTS", pct(s["prs"]), (0, 1), YEL),
        ("COMMITS", pct(s["commits"]), (-1, 0), MAG),
    ]
    mx = max([a[1] for a in axes] + [1])
    pts = []
    for _, p, (dx, dy), _ in axes:
        r = max(10, 0.92 * R * p / mx)
        pts.append((dx * r, dy * r))
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)

    rings = "".join(
        f'<polygon points="0,{-R*k:.0f} {R*k:.0f},0 0,{R*k:.0f} {-R*k:.0f},0" fill="none" stroke="{CYAN}" stroke-opacity="{0.10 + 0.08*i}" stroke-dasharray="{"4 6" if k < 1 else "none"}"/>'
        for i, k in enumerate([0.25, 0.5, 0.75, 1.0])
    )

    labels = []
    for name, p, (dx, dy), col in axes:
        lx, ly = dx * (R + 26), dy * (R + 26)
        anchor = "middle" if dx == 0 else ("start" if dx > 0 else "end")
        if dy < 0:
            ty1, ty2 = ly - 22, ly - 2
        elif dy > 0:
            ty1, ty2 = ly + 18, ly + 38
        else:
            ty1, ty2 = ly - 4, ly + 16
        labels.append(
            f'<text x="{lx:.0f}" y="{ty1:.0f}" text-anchor="{anchor}" font-family="{MONO}" font-size="22" font-weight="700" fill="{col}" filter="url(#soft)">{p:.0f}%</text>'
            f'<text x="{lx:.0f}" y="{ty2:.0f}" text-anchor="{anchor}" font-family="{MONO}" font-size="12" fill="#C9D1D9" letter-spacing="2">{name}</text>'
        )

    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#0A0A12" stroke="{axes[i][3]}" stroke-width="2.5">'
        f'<animate attributeName="r" values="4;7;4" dur="1.8s" begin="{i*0.25:.2f}s" repeatCount="indefinite"/></circle>'
        for i, (x, y) in enumerate(pts)
    )

    # left panel: bars
    bars = []
    order = [axes[3], axes[2], axes[1], axes[0]]  # commits, PR, issues, review
    for i, (name, p, _, col) in enumerate(order):
        y = 192 + i * 40
        w = 360 * p / 100
        bars.append(
            f'<text x="60" y="{y-8}" font-family="{MONO}" font-size="12" fill="#C9D1D9" letter-spacing="2">{name}</text>'
            f'<text x="440" y="{y-8}" text-anchor="end" font-family="{MONO}" font-size="12" font-weight="700" fill="{col}">{p:.0f}%</text>'
            f'<rect x="60" y="{y}" width="380" height="8" fill="#1A1A2A"/>'
            f'<rect x="60" y="{y}" width="0" height="8" fill="{col}" filter="url(#soft)">'
            f'<animate attributeName="width" from="0" to="{w*380/360:.1f}" dur="1.2s" begin="{0.2+i*0.15:.2f}s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines="0.2 0.8 0.2 1"/></rect>'
        )

    repos = s["repos"]
    rest = max(0, s["repo_total"] - len(repos))
    contrib = ", ".join(repos) if repos else "—"
    if len(contrib) > 56:
        contrib = contrib[:55] + "…"
    contrib = escape(contrib)
    contrib_line2 = f"and {rest} other repositories" if rest else ""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<style>
  .blink {{ animation: blink 1s infinite steps(1); }}
  @keyframes blink {{ 50% {{ opacity: 0; }} }}
  .breathe {{ animation: breathe 3s 1.4s infinite ease-in-out; }}
  @keyframes breathe {{ 0%,100% {{ fill-opacity: .22; }} 50% {{ fill-opacity: .45; }} }}
</style>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#05050C"/><stop offset="1" stop-color="#10001F"/>
  </linearGradient>
  <radialGradient id="aura" cx="{cx/W:.3f}" cy="{cy/H:.3f}" r=".35">
    <stop offset="0" stop-color="{MAG}" stop-opacity=".18"/><stop offset="1" stop-color="{MAG}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{CYAN}" stop-opacity="0"/><stop offset="1" stop-color="{CYAN}" stop-opacity=".35"/>
  </linearGradient>
  <filter id="soft" x="-20%" y="-50%" width="140%" height="200%">
    <feGaussianBlur stdDeviation="2.2" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <filter id="neon" x="-30%" y="-30%" width="160%" height="160%">
    <feGaussianBlur stdDeviation="5" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.2" fill="#000" opacity=".3"/></pattern>
</defs>

<rect width="{W}" height="{H}" rx="10" fill="url(#bg)"/>
<rect width="{W}" height="{H}" fill="url(#aura)"/>
<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="10" fill="none" stroke="{CYAN}" stroke-opacity=".6" stroke-width="2"/>
<line x1="560" y1="40" x2="560" y2="{H-40}" stroke="{CYAN}" stroke-opacity=".25" stroke-dasharray="3 5"/>

<!-- left panel -->
<text x="60" y="64" font-family="{MONO}" font-size="24" font-weight="700" fill="{CYAN}" letter-spacing="3" filter="url(#soft)">ACTIVITY_OVERVIEW<tspan class="blink">_</tspan></text>
<text x="60" y="96" font-family="{MONO}" font-size="13" fill="{GREEN}">&gt; contributed to</text>
<text x="76" y="118" font-family="{MONO}" font-size="13" fill="#E6FFFF">{contrib}</text>
<text x="76" y="140" font-family="{MONO}" font-size="13" fill="{GREEN}" opacity=".8">{contrib_line2}</text>
{''.join(bars)}
<text x="60" y="{H-28}" font-family="{MONO}" font-size="11" fill="#8B949E" letter-spacing="1">TOTAL {total} CONTRIBUTIONS // LAST 12 MONTHS</text>

<!-- radar -->
<g transform="translate({cx},{cy})">
  {rings}
  <g stroke="{CYAN}" stroke-opacity=".55" stroke-width="1.5">
    <line x1="0" y1="{-R}" x2="0" y2="{R}"/><line x1="{-R}" y1="0" x2="{R}" y2="0"/>
  </g>
  <path d="M0 0 L{R} 0 A{R} {R} 0 0 0 {R*math.cos(math.radians(-40)):.1f} {R*math.sin(math.radians(-40)):.1f} Z" fill="url(#sweep)">
    <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="4s" repeatCount="indefinite"/>
  </path>
  <g>
    <animateTransform attributeName="transform" type="scale" values="0;1.08;1" keyTimes="0;.7;1" dur="1.3s" fill="freeze"/>
    <polygon class="breathe" points="{poly}" fill="{MAG}" fill-opacity=".3" stroke="{MAG}" stroke-width="2.5" stroke-linejoin="round" filter="url(#neon)"/>
    {dots}
  </g>
  <circle r="3" fill="{CYAN}"/>
  {''.join(labels)}
</g>

<rect width="{W}" height="{H}" rx="10" fill="url(#scan)"/>
</svg>
'''


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    who, out = sys.argv[1], sys.argv[2]
    if who == "--sample":
        stats = {"commits": 53, "prs": 25, "issues": 11, "reviews": 11,
                 "repos": ["urassh/phalcon", "jiku0730/42-minishell", "urassh/risyu"], "repo_total": 32}
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        stats = fetch(who, token)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w") as f:
        f.write(render(stats))
    print(f"wrote {out}: {stats}")


if __name__ == "__main__":
    main()
