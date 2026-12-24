#!/usr/bin/env python3
"""
Generate custom theme-aware (dark & light) animated SVG assets and sync
live GitHub metrics into README.md using only the Python standard library.

Modes:
  --mode=preview  Generate SVGs offline (no network calls, honest placeholders)
  --mode=live     Fetch real GitHub stats & repos via REST + GraphQL APIs
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
README_PATH = ROOT / "README.md"

DEFAULT_USERNAME = "Ganesh-Reddy-Manda"
DISPLAY_NAME = "Ganesh Reddy Manda"
ROLE_LINES = [
    "Python Full Stack Developer",
    "Django REST + React Builder",
    "Shipping Real-World Web Apps",
]

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0B0F17",
        "bg_alt": "#0F172A",
        "card": "#111827",
        "card_soft": "#131C2E",
        "border": "#1F2A3E",
        "border_accent": "#2E4365",
        "grid": "#1E293B",
        "grid_opacity": "0.45",
        "text": "#F8FAFC",
        "text_sub": "#94A3B8",
        "text_muted": "#64748B",
        "cyan": "#38BDF8",
        "cyan_bg": "#0C2233",
        "cyan_border": "#164E63",
        "emerald": "#34D399",
        "emerald_bg": "#0A241E",
        "emerald_border": "#065F46",
        "indigo": "#818CF8",
        "indigo_bg": "#191C3B",
        "indigo_border": "#3730A3",
        "amber": "#FBBF24",
        "amber_bg": "#291E0B",
        "amber_border": "#92400E",
        "track": "#1E293B",
        "glow_opacity": "0.18",
        "badge_dot": "#34D399",
        "term_bar": "#0D1321",
        "shadow": "#000000",
    },
    "light": {
        "bg": "#FFFFFF",
        "bg_alt": "#F8FAFC",
        "card": "#F8FAFC",
        "card_soft": "#FFFFFF",
        "border": "#E2E8F0",
        "border_accent": "#CBD5E1",
        "grid": "#CBD5E1",
        "grid_opacity": "0.45",
        "text": "#0F172A",
        "text_sub": "#475569",
        "text_muted": "#64748B",
        "cyan": "#0284C7",
        "cyan_bg": "#E0F2FE",
        "cyan_border": "#BAE6FD",
        "emerald": "#059669",
        "emerald_bg": "#D1FAE5",
        "emerald_border": "#A7F3D0",
        "indigo": "#4F46E5",
        "indigo_bg": "#E0E7FF",
        "indigo_border": "#C7D2FE",
        "amber": "#D97706",
        "amber_bg": "#FEF3C7",
        "amber_border": "#FDE68A",
        "track": "#E2E8F0",
        "glow_opacity": "0.10",
        "badge_dot": "#059669",
        "term_bar": "#EEF2F7",
        "shadow": "#94A3B8",
    },
}

LANG_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "SCSS": "#C6538C",
    "SQL": "#E38C00",
    "Shell": "#89E051",
    "Dockerfile": "#384D54",
    "PLpgSQL": "#336790",
}

SKILL_COLUMNS = [
    (
        "FRONTEND",
        "cyan",
        [
            "React 19",
            "TypeScript",
            "JavaScript (ES6+)",
            "Vite",
            "Tailwind CSS",
            "HTML5 & CSS3",
            "React Router",
            "Leaflet.js",
        ],
    ),
    (
        "BACKEND & APIS",
        "emerald",
        [
            "Python 3.12",
            "Django 5",
            "Django REST",
            "REST API Design",
            "SimpleJWT Auth",
            "Webhooks",
            "CORS & Security",
            "Gunicorn",
        ],
    ),
    (
        "DATABASE & DATA",
        "indigo",
        [
            "PostgreSQL",
            "SQLite",
            "Django ORM",
            "SQL Queries",
            "Idempotency",
            "Data Modeling",
            "WhiteNoise",
            "dj-database-url",
        ],
    ),
    (
        "TOOLS & CLOUD",
        "amber",
        [
            "Git & GitHub",
            "GitHub Actions",
            "Render Deploy",
            "Vercel Deploy",
            "Axios & Fetch",
            "Recharts",
            "Postman / cURL",
            "VS Code",
        ],
    ),
]

SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif"
MONO = "'Cascadia Code', 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, monospace"


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def ist_now_label() -> str:
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    now = dt.datetime.now(ist)
    return now.strftime("%d %b %Y · %H:%M IST")


def approx_text_width(text: str, font_size: float = 12.0, mono: bool = False) -> float:
    factor = 0.62 if mono else 0.54
    return len(text) * font_size * factor


def format_num(value: int | None) -> str:
    if value is None:
        return "—"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)


def api_request(url: str, token: str | None = None, payload: dict[str, Any] | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{DEFAULT_USERNAME}-profile-generator",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def compute_streaks(days: list[dict[str, Any]]) -> tuple[int, int]:
    """Return (current_streak, longest_streak) from sorted contribution days."""
    if not days:
        return 0, 0
    longest = 0
    run = 0
    for day in days:
        if day.get("contributionCount", 0) > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0

    current = 0
    idx = len(days) - 1
    # Allow today to be 0 if yesterday had commits (fair timezone grace)
    if idx >= 0 and days[idx].get("contributionCount", 0) == 0:
        idx -= 1
    while idx >= 0 and days[idx].get("contributionCount", 0) > 0:
        current += 1
        idx -= 1
    return current, longest


def fetch_live_stats(username: str, token: str | None) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "synced": False,
        "username": username,
        "public_repos": None,
        "followers": None,
        "stars": None,
        "commits_year": None,
        "prs": None,
        "current_streak": None,
        "longest_streak": None,
        "languages": [],
        "recent_repos": [],
        "updated_at": ist_now_label(),
    }

    user_data = api_request(f"https://api.github.com/users/{username}", token)
    stats["public_repos"] = user_data.get("public_repos", 0)
    stats["followers"] = user_data.get("followers", 0)

    repos_data = api_request(
        f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=updated",
        token,
    )
    own_repos = [r for r in repos_data if not r.get("fork")]
    stats["stars"] = sum(int(r.get("stargazers_count", 0)) for r in own_repos)

    lang_bytes: dict[str, int] = {}
    for repo in own_repos[:25]:
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        try:
            repo_langs = api_request(lang_url, token)
            for lang, size in repo_langs.items():
                lang_bytes[lang] = lang_bytes.get(lang, 0) + int(size)
        except Exception:
            continue

    total_bytes = sum(lang_bytes.values())
    if total_bytes > 0:
        top = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:5]
        stats["languages"] = [
            {
                "name": name,
                "pct": round(size * 100.0 / total_bytes, 1),
                "color": LANG_COLORS.get(name, "#64748B"),
            }
            for name, size in top
        ]

    # Pick latest updated non-profile repos for README activity table
    recent = [r for r in own_repos if r.get("name", "").lower() != username.lower()][:4]
    stats["recent_repos"] = [
        {
            "name": r.get("name", ""),
            "url": r.get("html_url", ""),
            "description": (r.get("description") or "Full-stack project repository").strip(),
            "language": r.get("language") or "Mixed",
            "stars": int(r.get("stargazers_count", 0)),
            "pushed_at": (r.get("pushed_at") or "")[:10],
        }
        for r in recent
    ]

    # Use GraphQL if token is present for exact commit counts, PRs & streaks
    if token:
        query = """
        query($login: String!) {
          user(login: $login) {
            pullRequests { totalCount }
            contributionsCollection {
              totalCommitContributions
              restrictedContributionsCount
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    date
                    contributionCount
                  }
                }
              }
            }
          }
        }
        """
        try:
            gql = api_request(
                "https://api.github.com/graphql",
                token,
                payload={"query": query, "variables": {"login": username}},
            )
            user_node = (gql.get("data") or {}).get("user") or {}
            cc = user_node.get("contributionsCollection") or {}
            stats["prs"] = (user_node.get("pullRequests") or {}).get("totalCount")
            commits = int(cc.get("totalCommitContributions") or 0) + int(
                cc.get("restrictedContributionsCount") or 0
            )
            stats["commits_year"] = commits
            cal = cc.get("contributionCalendar") or {}
            days: list[dict[str, Any]] = []
            for week in cal.get("weeks") or []:
                days.extend(week.get("contributionDays") or [])
            days.sort(key=lambda d: d.get("date", ""))
            cur_s, long_s = compute_streaks(days)
            stats["current_streak"] = cur_s
            stats["longest_streak"] = long_s
        except Exception as exc:
            print(f"[warn] GraphQL query skipped: {exc}")

    stats["synced"] = True
    return stats


def preview_stats(username: str) -> dict[str, Any]:
    return {
        "synced": False,
        "username": username,
        "public_repos": None,
        "followers": None,
        "stars": None,
        "commits_year": None,
        "prs": None,
        "current_streak": None,
        "longest_streak": None,
        "languages": [
            {"name": "Python", "pct": 0.0, "color": LANG_COLORS["Python"]},
            {"name": "JavaScript", "pct": 0.0, "color": LANG_COLORS["JavaScript"]},
            {"name": "TypeScript", "pct": 0.0, "color": LANG_COLORS["TypeScript"]},
            {"name": "CSS", "pct": 0.0, "color": LANG_COLORS["CSS"]},
        ],
        "recent_repos": [],
        "updated_at": "Awaiting first GitHub Action sync",
    }


def generate_hero_svg(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    w, h = 1200, 320
    sync_text = (
        f"SYNCED · {esc(stats['updated_at'])}"
        if stats["synced"]
        else "AUTO-SYNC · EVERY 6H VIA ACTIONS"
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(DISPLAY_NAME)} — Full Stack Developer Hero Banner">
  <defs>
    <pattern id="grid-{theme_name}" width="32" height="32" patternUnits="userSpaceOnUse">
      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="{t['grid']}" stroke-opacity="{t['grid_opacity']}" stroke-width="0.7"/>
    </pattern>
    <radialGradient id="glow-a-{theme_name}" cx="20%" cy="25%" r="55%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="{t['glow_opacity']}"/>
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glow-b-{theme_name}" cx="85%" cy="75%" r="50%">
      <stop offset="0%" stop-color="{t['indigo']}" stop-opacity="{t['glow_opacity']}"/>
      <stop offset="100%" stop-color="{t['indigo']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="title-grad-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['text']}"/>
      <stop offset="65%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['indigo']}"/>
    </linearGradient>
    <linearGradient id="top-bar-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}"/>
      <stop offset="50%" stop-color="{t['emerald']}"/>
      <stop offset="100%" stop-color="{t['indigo']}"/>
    </linearGradient>
    <clipPath id="card-clip-{theme_name}">
      <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20"/>
    </clipPath>
  </defs>

  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
    .pulse {{
      animation: pulse 2.2s ease-in-out infinite;
      transform-origin: 70px 58px;
    }}
    .blink {{
      animation: blink 1.1s steps(1, end) infinite;
    }}
    .role-1 {{ animation: cycle1 9s ease-in-out infinite; }}
    .role-2 {{ animation: cycle2 9s ease-in-out infinite; opacity: 0; }}
    .role-3 {{ animation: cycle3 9s ease-in-out infinite; opacity: 0; }}
    .scan {{
      animation: scan 6.5s linear infinite;
    }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.45; transform: scale(1.4); }}
    }}
    @keyframes blink {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0; }}
    }}
    @keyframes cycle1 {{
      0%, 28% {{ opacity: 1; transform: translateY(0px); }}
      33%, 95% {{ opacity: 0; transform: translateY(-6px); }}
      100% {{ opacity: 1; transform: translateY(0px); }}
    }}
    @keyframes cycle2 {{
      0%, 30% {{ opacity: 0; transform: translateY(6px); }}
      35%, 61% {{ opacity: 1; transform: translateY(0px); }}
      66%, 100% {{ opacity: 0; transform: translateY(-6px); }}
    }}
    @keyframes cycle3 {{
      0%, 63% {{ opacity: 0; transform: translateY(6px); }}
      68%, 94% {{ opacity: 1; transform: translateY(0px); }}
      99%, 100% {{ opacity: 0; transform: translateY(-6px); }}
    }}
    @keyframes scan {{
      0% {{ transform: translateX(-200px); }}
      100% {{ transform: translateX(1300px); }}
    }}
  </style>

  <g clip-path="url(#card-clip-{theme_name})">
    <rect x="0" y="0" width="{w}" height="{h}" fill="{t['bg']}"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#grid-{theme_name})"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#glow-a-{theme_name})"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#glow-b-{theme_name})"/>
    <rect x="0" y="0" width="{w}" height="4" fill="url(#top-bar-{theme_name})"/>
    <rect class="scan" x="0" y="0" width="160" height="4" fill="{t['text']}" opacity="0.45"/>

    <!-- Status Pill -->
    <rect x="52" y="42" width="272" height="32" rx="16" fill="{t['emerald_bg']}" stroke="{t['emerald_border']}" stroke-width="1"/>
    <circle cx="70" cy="58" r="4.5" fill="{t['badge_dot']}" class="pulse"/>
    <circle cx="70" cy="58" r="4.5" fill="{t['badge_dot']}"/>
    <text x="84" y="62.5" class="mono" font-size="11.5" font-weight="600" letter-spacing="0.9" fill="{t['emerald']}">OPEN TO FULL STACK ROLES</text>

    <!-- Main Name -->
    <text x="52" y="138" class="sans" font-size="52" font-weight="800" letter-spacing="-1.2" fill="url(#title-grad-{theme_name})">{esc(DISPLAY_NAME)}</text>

    <!-- Animated Cycling Subtitle -->
    <g>
      <text x="54" y="182" class="sans role-1" font-size="22" font-weight="600" fill="{t['text']}">{esc(ROLE_LINES[0])}</text>
      <text x="54" y="182" class="sans role-2" font-size="22" font-weight="600" fill="{t['text']}">{esc(ROLE_LINES[1])}</text>
      <text x="54" y="182" class="sans role-3" font-size="22" font-weight="600" fill="{t['text']}">{esc(ROLE_LINES[2])}</text>
    </g>

    <!-- Short Value Line -->
    <text x="54" y="218" class="sans" font-size="15.5" fill="{t['text_sub']}">Building clean REST APIs, responsive React UIs, and production-ready products.</text>

    <!-- Compact Core Pills -->
    <g transform="translate(54, 244)">
      <rect x="0" y="0" width="90" height="30" rx="8" fill="{t['cyan_bg']}" stroke="{t['cyan_border']}" stroke-width="1"/>
      <text x="45" y="19.5" text-anchor="middle" class="mono" font-size="12" font-weight="600" fill="{t['cyan']}">Python</text>

      <rect x="102" y="0" width="92" height="30" rx="8" fill="{t['emerald_bg']}" stroke="{t['emerald_border']}" stroke-width="1"/>
      <text x="148" y="19.5" text-anchor="middle" class="mono" font-size="12" font-weight="600" fill="{t['emerald']}">Django</text>

      <rect x="206" y="0" width="84" height="30" rx="8" fill="{t['indigo_bg']}" stroke="{t['indigo_border']}" stroke-width="1"/>
      <text x="248" y="19.5" text-anchor="middle" class="mono" font-size="12" font-weight="600" fill="{t['indigo']}">React</text>

      <rect x="302" y="0" width="122" height="30" rx="8" fill="{t['amber_bg']}" stroke="{t['amber_border']}" stroke-width="1"/>
      <text x="363" y="19.5" text-anchor="middle" class="mono" font-size="12" font-weight="600" fill="{t['amber']}">PostgreSQL</text>
    </g>

    <!-- Right Terminal Card -->
    <g transform="translate(756, 44)">
      <rect x="0" y="0" width="392" height="232" rx="14" fill="{t['card']}" stroke="{t['border_accent']}" stroke-width="1.2"/>
      <rect x="0" y="0" width="392" height="36" rx="14" fill="{t['term_bar']}"/>
      <rect x="0" y="22" width="392" height="14" fill="{t['term_bar']}"/>
      <line x1="0" y1="36" x2="392" y2="36" stroke="{t['border']}" stroke-width="1"/>

      <!-- Window dots -->
      <circle cx="20" cy="18" r="5" fill="#EF4444" opacity="0.9"/>
      <circle cx="38" cy="18" r="5" fill="#F59E0B" opacity="0.9"/>
      <circle cx="56" cy="18" r="5" fill="#10B981" opacity="0.9"/>
      <text x="372" y="22" text-anchor="end" class="mono" font-size="11" fill="{t['text_muted']}">stack.config.py</text>

      <!-- Terminal Lines -->
      <text x="22" y="68" class="mono" font-size="12.5" fill="{t['text_muted']}">$</text>
      <text x="38" y="68" class="mono" font-size="12.5" fill="{t['text']}">whoami --stack</text>

      <text x="22" y="100" class="mono" font-size="12" fill="{t['cyan']}">frontend</text>
      <text x="100" y="100" class="mono" font-size="12" fill="{t['text_muted']}">-&gt;</text>
      <text x="124" y="100" class="mono" font-size="12" fill="{t['text']}">React 19 · TS · Vite</text>

      <text x="22" y="126" class="mono" font-size="12" fill="{t['emerald']}">backend </text>
      <text x="100" y="126" class="mono" font-size="12" fill="{t['text_muted']}">-&gt;</text>
      <text x="124" y="126" class="mono" font-size="12" fill="{t['text']}">Django 5 · DRF · JWT</text>

      <text x="22" y="152" class="mono" font-size="12" fill="{t['indigo']}">database</text>
      <text x="100" y="152" class="mono" font-size="12" fill="{t['text_muted']}">-&gt;</text>
      <text x="124" y="152" class="mono" font-size="12" fill="{t['text']}">PostgreSQL · SQLite</text>

      <text x="22" y="178" class="mono" font-size="12" fill="{t['amber']}">deploy  </text>
      <text x="100" y="178" class="mono" font-size="12" fill="{t['text_muted']}">-&gt;</text>
      <text x="124" y="178" class="mono" font-size="12" fill="{t['text']}">Render · Vercel · CI</text>

      <line x1="22" y1="196" x2="370" y2="196" stroke="{t['border']}" stroke-width="1"/>
      <circle cx="28" cy="214" r="3.5" fill="{t['emerald']}"/>
      <text x="40" y="218" class="mono" font-size="10.2" letter-spacing="0.4" fill="{t['text_muted']}">{sync_text}</text>
      <rect x="356" y="207" width="8" height="13" rx="1.5" fill="{t['cyan']}" class="blink"/>
    </g>
  </g>

  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="20" fill="none" stroke="{t['border']}" stroke-width="1.2"/>
</svg>
"""


def generate_architecture_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 1200, 210
    nodes = [
        ("01", "CLIENT UI", "React 19 · Vite", "Tailwind · Leaflet", t["cyan"], t["cyan_bg"], t["cyan_border"]),
        ("02", "AUTH & API", "Django REST", "SimpleJWT · CORS", t["emerald"], t["emerald_bg"], t["emerald_border"]),
        ("03", "LOGIC", "Python Services", "Orders · Webhooks", t["indigo"], t["indigo_bg"], t["indigo_border"]),
        ("04", "STORAGE", "PostgreSQL", "SQLite · ORM", t["amber"], t["amber_bg"], t["amber_border"]),
        ("05", "SHIP LIVE", "Render · Vercel", "Gunicorn · Actions", t["cyan"], t["cyan_bg"], t["cyan_border"]),
    ]
    card_w, card_h = 196, 114
    gap = 34
    start_x = 42
    y = 66

    node_svgs = []
    arrow_svgs = []
    for i, (num, title, l1, l2, accent, bg, bdr) in enumerate(nodes):
        x = start_x + i * (card_w + gap)
        node_svgs.append(f"""
    <g transform="translate({x}, {y})">
      <rect x="0" y="0" width="{card_w}" height="{card_h}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
      <rect x="0" y="0" width="{card_w}" height="4" rx="2" fill="{accent}"/>
      <rect x="16" y="18" width="32" height="20" rx="6" fill="{bg}" stroke="{bdr}" stroke-width="1"/>
      <text x="32" y="32" text-anchor="middle" class="mono" font-size="10.5" font-weight="700" fill="{accent}">{num}</text>
      <text x="16" y="60" class="mono" font-size="12" font-weight="700" letter-spacing="0.8" fill="{t['text']}">{esc(title)}</text>
      <text x="16" y="82" class="sans" font-size="12.5" font-weight="600" fill="{t['text_sub']}">{esc(l1)}</text>
      <text x="16" y="100" class="sans" font-size="11.5" fill="{t['text_muted']}">{esc(l2)}</text>
    </g>""")
        if i < len(nodes) - 1:
            x1 = x + card_w + 3
            x2 = x + card_w + gap - 3
            cy = y + card_h / 2
            arrow_svgs.append(f"""
    <g>
      <line x1="{x1}" y1="{cy}" x2="{x2}" y2="{cy}" stroke="{t['border_accent']}" stroke-width="2" stroke-dasharray="4 4"/>
      <polygon points="{x2},{cy} {x2 - 6},{cy - 4} {x2 - 6},{cy + 4}" fill="{accent}"/>
      <circle r="3.5" fill="{accent}">
        <animateMotion dur="2.2s" begin="{i * 0.35:.2f}s" repeatCount="indefinite" path="M {x1},{cy} L {x2},{cy}"/>
      </circle>
    </g>""")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Full Stack Architecture Flow">
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
  </style>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="42" y="38" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="{t['cyan']}">HOW I BUILD END-TO-END</text>
  <text x="1158" y="38" text-anchor="end" class="sans" font-size="12" fill="{t['text_muted']}">Concept → Database → Deployed Product</text>
  {''.join(arrow_svgs)}
  {''.join(node_svgs)}
</svg>
"""


def generate_skills_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 1200, 290
    col_w = 270
    gap = 18
    start_x = 33
    start_y = 60

    color_map = {
        "cyan": (t["cyan"], t["cyan_bg"], t["cyan_border"]),
        "emerald": (t["emerald"], t["emerald_bg"], t["emerald_border"]),
        "indigo": (t["indigo"], t["indigo_bg"], t["indigo_border"]),
        "amber": (t["amber"], t["amber_bg"], t["amber_border"]),
    }

    cols_svg = []
    for idx, (label, ckey, items) in enumerate(SKILL_COLUMNS):
        x = start_x + idx * (col_w + gap)
        accent, bg, bdr = color_map[ckey]
        pills = []
        px, py = 16, 48
        max_inner = col_w - 32
        for item in items:
            pw = min(max_inner, max(68, int(approx_text_width(item, 11.2, mono=False) + 22)))
            if px + pw > col_w - 14:
                px = 16
                py += 36
            pills.append(
                f'<rect x="{px}" y="{py}" width="{pw}" height="28" rx="8" fill="{bg}" stroke="{bdr}" stroke-width="1"/>'
                f'<text x="{px + pw / 2:.1f}" y="{py + 18}" text-anchor="middle" class="sans" font-size="11.2" font-weight="600" fill="{t["text"]}">{esc(item)}</text>'
            )
            px += pw + 8

        cols_svg.append(f"""
    <g transform="translate({x}, {start_y})">
      <rect x="0" y="0" width="{col_w}" height="202" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
      <circle cx="22" cy="24" r="4.5" fill="{accent}"/>
      <text x="34" y="28" class="mono" font-size="11.2" font-weight="700" letter-spacing="0.9" fill="{accent}">{esc(label)}</text>
      {''.join(pills)}
    </g>""")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Technical Stack Bento Card">
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
  </style>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="33" y="38" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="{t['emerald']}">CORE TOOLKIT</text>
  <text x="1167" y="38" text-anchor="end" class="sans" font-size="12" fill="{t['text_muted']}">Tools used in real shipped projects — no fluff</text>
  {''.join(cols_svg)}
</svg>
"""


def generate_stats_svg(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    w, h = 1200, 260

    metrics = [
        ("PUBLIC REPOS", format_num(stats["public_repos"]), t["cyan"], "Owned repositories"),
        ("COMMITS (1Y)", format_num(stats["commits_year"]), t["emerald"], "Contributions shipped"),
        ("CURRENT STREAK", f"{stats['current_streak']}d" if stats["current_streak"] is not None else "—", t["amber"], f"Best: {stats['longest_streak']}d" if stats["longest_streak"] is not None else "Syncs via Actions"),
        ("TOTAL STARS", format_num(stats["stars"]), t["indigo"], f"{format_num(stats['followers'])} followers" if stats["followers"] is not None else "GitHub community"),
    ]

    tile_w = 180
    tile_gap = 16
    tile_svgs = []
    for i, (label, val, accent, sub) in enumerate(metrics):
        tx = 32 + i * (tile_w + tile_gap)
        tile_svgs.append(f"""
    <g transform="translate({tx}, 66)">
      <rect x="0" y="0" width="{tile_w}" height="154" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
      <rect x="0" y="0" width="{tile_w}" height="3.5" rx="2" fill="{accent}"/>
      <text x="18" y="30" class="mono" font-size="10.2" font-weight="700" letter-spacing="0.8" fill="{t['text_muted']}">{esc(label)}</text>
      <text x="18" y="88" class="sans" font-size="38" font-weight="800" fill="{t['text']}">{esc(val)}</text>
      <line x1="18" y1="112" x2="{tile_w - 18}" y2="112" stroke="{t['border']}" stroke-width="1"/>
      <text x="18" y="134" class="sans" font-size="11.5" fill="{t['text_sub']}">{esc(sub)}</text>
    </g>""")

    # Right panel: Top languages bar & legend
    panel_x = 816
    panel_w = 352
    bar_w = panel_w - 36
    langs = stats.get("languages") or []
    bar_segs = []
    legend_items = []
    if stats["synced"] and langs and sum(l["pct"] for l in langs) > 0:
        total_pct = sum(l["pct"] for l in langs)
        cursor_x = 0.0
        for idx, lang in enumerate(langs):
            seg_w = (lang["pct"] / total_pct) * bar_w
            if idx == len(langs) - 1:
                seg_w = max(0.0, bar_w - cursor_x)
            bar_segs.append(
                f'<rect x="{cursor_x:.2f}" y="0" width="{seg_w:.2f}" height="14" fill="{lang["color"]}"/>'
            )
            cursor_x += seg_w

        for idx, lang in enumerate(langs[:5]):
            col = idx % 2
            row = idx // 2
            lx = 18 + col * 165
            ly = 88 + row * 24
            legend_items.append(
                f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{lang["color"]}"/>'
                f'<text x="{lx + 16}" y="{ly}" class="sans" font-size="12" font-weight="600" fill="{t["text"]}">{esc(lang["name"])}</text>'
                f'<text x="{lx + 148}" y="{ly}" text-anchor="end" class="mono" font-size="11.5" fill="{t["text_muted"]}">{lang["pct"]:.1f}%</text>'
            )
        sync_note = f"Live data · {esc(stats['updated_at'])}"
    else:
        # Clean honest preview bar before first Actions sync
        placeholder = [
            ("Python", 40, LANG_COLORS["Python"]),
            ("JavaScript", 25, LANG_COLORS["JavaScript"]),
            ("TypeScript", 20, LANG_COLORS["TypeScript"]),
            ("CSS", 15, LANG_COLORS["CSS"]),
        ]
        cursor_x = 0.0
        for name, pct, color in placeholder:
            seg_w = (pct / 100.0) * bar_w
            bar_segs.append(
                f'<rect x="{cursor_x:.2f}" y="0" width="{seg_w:.2f}" height="14" fill="{color}" opacity="0.45"/>'
            )
            cursor_x += seg_w
        legend_items.append(
            f'<text x="18" y="102" class="sans" font-size="12" fill="{t["text_sub"]}">Stats auto-populate on first GitHub Actions run.</text>'
            f'<text x="18" y="124" class="mono" font-size="10.8" fill="{t["cyan"]}">Workflow: .github/workflows/update-profile.yml</text>'
        )
        sync_note = "Zero third-party downtime · Self-hosted SVG"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Live GitHub Telemetry">
  <defs>
    <clipPath id="lang-bar-{theme_name}">
      <rect x="0" y="0" width="{bar_w}" height="14" rx="7"/>
    </clipPath>
  </defs>
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
  </style>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1.2"/>
  <text x="32" y="38" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="{t['indigo']}">LIVE GITHUB TELEMETRY</text>
  <text x="1168" y="38" text-anchor="end" class="sans" font-size="12" fill="{t['text_muted']}">{sync_note}</text>

  {''.join(tile_svgs)}

  <!-- Top Languages Card -->
  <g transform="translate({panel_x}, 66)">
    <rect x="0" y="0" width="{panel_w}" height="154" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.2"/>
    <text x="18" y="30" class="mono" font-size="10.2" font-weight="700" letter-spacing="0.8" fill="{t['text_muted']}">TOP LANGUAGES</text>
    <g transform="translate(18, 46)" clip-path="url(#lang-bar-{theme_name})">
      <rect x="0" y="0" width="{bar_w}" height="14" fill="{t['track']}"/>
      {''.join(bar_segs)}
    </g>
    {''.join(legend_items)}
  </g>

  <text x="32" y="242" class="mono" font-size="10.2" fill="{t['text_muted']}">github.com/{esc(stats['username'])} · Powered by GitHub Actions + native SVG</text>
</svg>
"""


def update_readme_recent_repos(stats: dict[str, Any]) -> None:
    if not README_PATH.exists():
        return
    recent = stats.get("recent_repos") or []
    if not recent:
        return

    lines = [
        "| Repository | Description | Language | Updated |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for r in recent:
        desc = r["description"].replace("|", "\\|")
        if len(desc) > 72:
            desc = desc[:69].rstrip() + "..."
        star_txt = f" · ⭐ {r['stars']}" if r["stars"] > 0 else ""
        lines.append(
            f"| [**{r['name']}**]({r['url']}){star_txt} | {desc} | `{r['language']}` | `{r['pushed_at']}` |"
        )
    block = "\n".join(lines)

    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(<!-- RECENT_REPOS:START -->)(.*?)(<!-- RECENT_REPOS:END -->)",
        re.DOTALL,
    )
    if pattern.search(content):
        updated = pattern.sub(rf"\1\n{block}\n\3", content)
        README_PATH.write_text(updated, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["preview", "live"], default="preview")
    parser.add_argument(
        "--username",
        default=os.environ.get("GITHUB_REPOSITORY_OWNER") or DEFAULT_USERNAME,
    )
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if args.mode == "live":
        try:
            stats = fetch_live_stats(args.username, token)
            print(f"[ok] Fetched live GitHub data for {args.username}")
        except urllib.error.URLError as exc:
            print(f"[warn] Live fetch failed ({exc}); keeping preview mode output.")
            stats = preview_stats(args.username)
    else:
        stats = preview_stats(args.username)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme_name in ("dark", "light"):
        (ASSETS_DIR / f"hero-{theme_name}.svg").write_text(
            generate_hero_svg(theme_name, stats), encoding="utf-8"
        )
        (ASSETS_DIR / f"architecture-{theme_name}.svg").write_text(
            generate_architecture_svg(theme_name), encoding="utf-8"
        )
        (ASSETS_DIR / f"skills-{theme_name}.svg").write_text(
            generate_skills_svg(theme_name), encoding="utf-8"
        )
        (ASSETS_DIR / f"stats-{theme_name}.svg").write_text(
            generate_stats_svg(theme_name, stats), encoding="utf-8"
        )

    if args.mode == "live" and stats["synced"]:
        update_readme_recent_repos(stats)

    print(f"[ok] Generated 8 SVGs in {ASSETS_DIR}")


if __name__ == "__main__":
    main()
