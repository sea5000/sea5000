#!/usr/bin/env python3
"""Generate the profile README and its SVGs from live GitHub data.

Standard library only, so it runs on a bare GitHub Actions runner.
Token: $GITHUB_TOKEN, else `gh auth token`.

    python3 scripts/generate.py
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import os
import subprocess
import sys
import urllib.request
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CONFIG = json.loads((ROOT / "config.json").read_text())
USER = CONFIG["username"]

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
FALLBACK_COLORS = ["#22C55E", "#E11D48", "#0EA5E9", "#F59E0B", "#8B5CF6", "#10B981"]
LANG_ABBR = {"Python": "Py", "HTML": "Ht", "Astro": "As", "JavaScript": "JS",
             "TypeScript": "TS", "Jupyter Notebook": "Nb", "CSS": "Cs"}


# --------------------------------------------------------------------------- data
def token() -> str:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok
    try:
        return subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except Exception:
        sys.exit("Set GITHUB_TOKEN or log in with `gh auth login`.")


TOKEN = token()


def api(path: str, body: dict | None = None):
    url = path if path.startswith("http") else f"https://api.github.com{path}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                 "User-Agent": "profile-readme-generator"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def fetch():
    user = api(f"/users/{USER}")
    repos = [r for r in api(f"/users/{USER}/repos?per_page=100&type=owner")
             if not r["fork"] and not r["private"] and not r["archived"]
             and r["name"] not in CONFIG["exclude"]]
    for r in repos:
        r["languages"] = api(f"/repos/{USER}/{r['name']}/languages")
    q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
           totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    cal = api("https://api.github.com/graphql", {"query": q, "variables": {"u": USER}})
    cal = cal["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    with urllib.request.urlopen(user["avatar_url"] + "&s=160", timeout=30) as r:
        avatar = base64.b64encode(r.read()).decode()
    return user, repos, cal, avatar


# --------------------------------------------------------------------------- helpers
def esc(s) -> str:
    return escape(str(s), quote=True)


def trunc(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def wrap(text: str, width: int, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}" if cur else w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = trunc(lines[-1] + " …", width) if len(lines[-1]) + 2 > width else lines[-1] + " …"
    return lines


def color_for(lang: str, i: int = 0) -> str:
    return CONFIG["line_colors"].get(lang, FALLBACK_COLORS[i % len(FALLBACK_COLORS)])


def line_of(repo) -> str | None:
    return CONFIG["line_overrides"].get(repo["name"]) or repo["language"]


def month(iso: str) -> str:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %Y")


def font_face() -> str:
    b64 = base64.b64encode((ROOT / "fonts/VT323-subset.woff2").read_bytes()).decode()
    return f"@font-face{{font-family:'VT';src:url(data:font/woff2;base64,{b64}) format('woff2');}}"


def svg(w: int, h: int, body: str, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(title)}">'
            f"<title>{esc(title)}</title>{body}</svg>\n")


def streaks(days: list[dict]) -> tuple[int, int]:
    longest = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        longest = max(longest, run)
    cur, seq = 0, list(days)
    if seq and seq[-1]["contributionCount"] == 0:   # today not done yet: don't break the streak
        seq = seq[:-1]
    for d in reversed(seq):
        if not d["contributionCount"]:
            break
        cur += 1
    return cur, longest


# --------------------------------------------------------------------------- CRT pieces
PHOSPHOR, PHOSPHOR_DIM = "#8CFFA8", "#3E9C5A"

CRT_DEFS = """
<filter id="glow" x="-10%" y="-30%" width="120%" height="160%">
  <feGaussianBlur stdDeviation="1.6" result="b"/>
  <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">
  <rect width="4" height="1.6" fill="#000" opacity=".38"/>
</pattern>
<radialGradient id="crt" cx="50%" cy="45%" r="70%">
  <stop offset="0" stop-color="#103a1f"/><stop offset=".6" stop-color="#08200f"/><stop offset="1" stop-color="#020904"/>
</radialGradient>
<radialGradient id="vig" cx="50%" cy="50%" r="72%">
  <stop offset=".62" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".75"/>
</radialGradient>
<linearGradient id="roll" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#9dffb5" stop-opacity="0"/><stop offset=".5" stop-color="#9dffb5" stop-opacity=".07"/>
  <stop offset="1" stop-color="#9dffb5" stop-opacity="0"/>
</linearGradient>
<linearGradient id="wood" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#9a6634"/><stop offset=".5" stop-color="#7c4c22"/><stop offset="1" stop-color="#5e3816"/>
</linearGradient>
<filter id="grain" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency="0.004 0.22" numOctaves="2" seed="7"/>
  <feColorMatrix values="0 0 0 0 .2  0 0 0 0 .1  0 0 0 0 .03  0 0 0 .55 0"/>
  <feComposite in2="SourceGraphic" operator="in"/>
</filter>
<filter id="noise" x="0" y="0" width="100%" height="100%">
  <feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="1" seed="1">
    <animate attributeName="seed" values="1;5;9;13;17;21" dur=".36s" calcMode="discrete" repeatCount="indefinite"/>
  </feTurbulence>
  <feColorMatrix type="saturate" values="0"/>
  <feComponentTransfer><feFuncA type="table" tableValues="1 1"/></feComponentTransfer>
</filter>
"""


def crt_overlay(x, y, w, h, rx) -> str:
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="url(#scan)"/>'
            f'<rect class="roll" x="{x}" y="{y - 80}" width="{w}" height="80" fill="url(#roll)"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="url(#vig)"/>'
            f'<path d="M{x + rx * .9} {y + 14} Q{x + w * .45} {y + 2} {x + w * .82} {y + 18} '
            f'Q{x + w * .45} {y + 12} {x + rx * .9} {y + 30}Z" fill="#fff" opacity=".05"/>')


def vt(x, y, s, size, fill=PHOSPHOR, anchor="start", extra="") -> str:
    return (f'<text x="{x}" y="{y}" font-family="VT,monospace" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" {extra}>{esc(s)}</text>')


# --------------------------------------------------------------------------- 1. Retro TV
def tv_svg(user, repos, cal) -> str:
    W, H = 900, 500
    by_name = {r["name"]: r for r in repos}
    feats = [(f, by_name[f["repo"]]) for f in CONFIG["featured"] if f["repo"] in by_name]
    sx, sy, sw, sh = 113, 133, 524, 274          # screen
    px = sx + 30                                   # text left
    n = len(feats) + 1
    dur = 5.0
    T = n * dur
    vis = 100 / n

    chans = []
    # CH 00 — station ident
    lines = "".join(vt(px, sy + 128 + i * 30, s, 27, PHOSPHOR_DIM if i else PHOSPHOR) for i, s in enumerate(CONFIG["ident"]))
    chans.append(
        vt(px, sy + 44, "STATION IDENT", 24, PHOSPHOR_DIM) + vt(sx + sw - 30, sy + 44, "CH 00", 26, PHOSPHOR_DIM, "end")
        + vt(px, sy + 92, trunc(CONFIG["name"].upper(), 22), 50)
        + lines
        + vt(px, sy + sh - 28, f"{len(repos)} PUBLIC REPOS · {cal['totalContributions']} CONTRIBUTIONS", 22, PHOSPHOR_DIM)
    )
    for i, (f, r) in enumerate(feats, 1):
        desc = wrap(f.get("tv") or r["description"] or "", 38, 3)
        lang = (line_of(r) or "code").upper()
        chans.append(
            vt(px, sy + 44, "NOW SHOWING", 24, PHOSPHOR_DIM) + vt(sx + sw - 30, sy + 44, f"CH {i:02d}", 26, PHOSPHOR_DIM, "end")
            + vt(px, sy + 92, trunc(r["name"].upper(), 22), 50)
            + "".join(vt(px, sy + 132 + k * 30, s, 27) for k, s in enumerate(desc))
            + vt(px, sy + sh - 28, f"▶ {lang}  ·  ★ {r['stargazers_count']}  ·  UPDATED {month(r['pushed_at']).upper()}", 22, PHOSPHOR_DIM)
        )
    groups = "".join(f'<g class="ch" style="animation-delay:{i * dur - T:.2f}s">{c}</g>' for i, c in enumerate(chans))

    css = f"""<style>{font_face()}
.ch{{opacity:0;animation:show {T}s linear infinite}}
@keyframes show{{0%,{vis - 0.05:.3f}%{{opacity:1}}{vis:.3f}%,100%{{opacity:0}}}}
.static{{opacity:0;animation:fizz {dur}s linear infinite}}
@keyframes fizz{{0%{{opacity:.8}}5%{{opacity:.15}}7%,96%{{opacity:0}}100%{{opacity:.8}}}}
.knob{{animation:turn {T}s steps({n}) infinite}}
@keyframes turn{{to{{transform:rotate(360deg)}}}}
.roll{{animation:roll 7s linear infinite}}
@keyframes roll{{from{{transform:translateY(0)}}to{{transform:translateY({sh + 80}px)}}}}
.flick{{animation:flick 3.3s steps(1) infinite}}
@keyframes flick{{0%,100%{{opacity:1}}41%{{opacity:.93}}43%{{opacity:1}}77%{{opacity:.96}}}}
.live{{animation:blink 1.2s steps(1) infinite}}
@keyframes blink{{50%{{opacity:.15}}}}
@media (prefers-reduced-motion:reduce){{.ch,.static,.knob,.roll,.flick,.live{{animation:none}}.ch:first-of-type{{opacity:1}}}}
</style>"""

    grille = "".join(f'<rect x="712" y="{318 + k * 11}" width="76" height="5" rx="2.5" fill="#3a2410" opacity=".85"/>' for k in range(6))
    body = f"""{css}<defs>{CRT_DEFS}
<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="34"/></clipPath>
<radialGradient id="bgglow" cx="50%" cy="0%" r="80%"><stop offset="0" stop-color="#173b22"/><stop offset="1" stop-color="#0b0f0d"/></radialGradient>
<radialGradient id="knobg" cx="35%" cy="30%" r="80%"><stop offset="0" stop-color="#5a5a5a"/><stop offset="1" stop-color="#1b1b1b"/></radialGradient>
</defs>
<rect width="{W}" height="{H}" rx="18" fill="url(#bgglow)"/>
<g stroke="#2b2b2b" stroke-width="5" stroke-linecap="round"><line x1="450" y1="80" x2="370" y2="14"/><line x1="450" y1="80" x2="545" y2="22"/></g>
<circle cx="370" cy="14" r="6" fill="#444"/><circle cx="545" cy="22" r="6" fill="#444"/>
<path d="M410 80 Q450 56 490 80Z" fill="#2a2a2a"/>
<path d="M150 458 l-14 26 h36 l8 -26Z M750 458 l14 26 h-36 l-8 -26Z" fill="#2b1a0b"/>
<rect x="60" y="80" width="780" height="380" rx="36" fill="url(#wood)"/>
<rect x="60" y="80" width="780" height="380" rx="36" fill="#000" filter="url(#grain)"/>
<rect x="72" y="92" width="756" height="356" rx="28" fill="none" stroke="#000" stroke-opacity=".28" stroke-width="2"/>
<rect x="61" y="81" width="778" height="378" rx="35" fill="none" stroke="#c48a4e" stroke-opacity=".35" stroke-width="2"/>
<rect x="95" y="115" width="560" height="310" rx="46" fill="#151515"/>
<rect x="99" y="119" width="552" height="302" rx="43" fill="none" stroke="#333" stroke-width="2"/>
<g clip-path="url(#screen)">
  <rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#crt)"/>
  <g class="flick" filter="url(#glow)">{groups}
    <g class="live"><circle cx="{sx + sw - 92}" cy="{sy + sh - 35}" r="5" fill="#ff4d4d"/>{vt(sx + sw - 30, sy + sh - 28, "LIVE", 22, "#ff6b6b", "end")}</g>
  </g>
  <rect class="static" x="{sx}" y="{sy}" width="{sw}" height="{sh}" filter="url(#noise)"/>
  {crt_overlay(sx, sy, sw, sh, 34)}
</g>
<g transform="translate(750 170)"><circle r="31" fill="#2a1a0c" opacity=".6" transform="translate(2 3)"/><circle r="30" fill="url(#knobg)"/>
  <g class="knob"><rect x="-4" y="-26" width="8" height="18" rx="3" fill="#ddd"/></g></g>
<g transform="translate(750 262)"><circle r="31" fill="#2a1a0c" opacity=".6" transform="translate(2 3)"/><circle r="30" fill="url(#knobg)"/>
  <rect x="-4" y="-26" width="8" height="18" rx="3" fill="#ddd" transform="rotate(35)"/></g>
<text x="750" y="219" font-family="{MONO}" font-size="12" font-weight="700" fill="#f3d9b5" text-anchor="middle" letter-spacing="2">CH</text>
<text x="750" y="311" font-family="{MONO}" font-size="12" font-weight="700" fill="#f3d9b5" text-anchor="middle" letter-spacing="2">VOL</text>
{grille}
<text x="750" y="410" font-family="{MONO}" font-size="14" font-weight="700" fill="#f3d9b5" text-anchor="middle" letter-spacing="1.5">@{esc(USER.upper())}</text>
<circle cx="702" cy="430" r="3" fill="#7CFF9B" class="live"/>
"""
    return svg(W, H, body, f"{CONFIG['name']}: a retro TV cycling through featured projects")


# --------------------------------------------------------------------------- 2. Metro map
def metro_svg(repos, avatar) -> str:
    W, H = 1000, 580
    hx, hy, hr = 500, 340, 46
    lines: dict[str, list] = {}
    for r in sorted(repos, key=lambda r: r["pushed_at"], reverse=True):
        lang = line_of(r)
        if lang:
            lines.setdefault(lang, []).append(r)
    ordered = sorted(lines.items(), key=lambda kv: -len(kv[1]))[:5]
    offsets = [0, -1, 1, -2, 2]
    tiers = max(1, math.ceil((len(ordered) - 1) / 2))   # lines on each side of the centre line
    gap = min(108, 216 // tiers)
    featured = {f["repo"] for f in CONFIG["featured"]}

    tracks, stops, labels, pills = [], [], [], []
    for idx, (lang, rs) in enumerate(ordered):
        col = color_for(lang, idx)
        y = hy + offsets[idx] * gap
        dy = abs(y - hy)
        bend = hx - (dy if dy else hr)
        left_x, right_x = 172, W - 172
        tracks.append(
            f'<path d="M{left_x} {y} H{hx - dy} L{hx} {hy} L{hx + dy} {y} H{right_x}" '
            f'fill="none" stroke="{col}" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/>')
        half = math.ceil(len(rs) / 2)
        for side, group in ((-1, rs[:half]), (1, rs[half:])):
            if not group:
                continue
            a, b = left_x + 48, bend - 34          # usable span, measured outward from the pill
            k = len(group)
            step = (b - a) / max(k, 1)
            for j, r in enumerate(group):
                off = a + step * (j + 0.5)
                x = off if side < 0 else W - off
                big = r["name"] in featured
                stops.append(
                    f'<circle cx="{x:.1f}" cy="{y}" r="{9 if big else 7}" fill="{"#fff" if big else "#0b1220"}" '
                    f'stroke="{col if not big else "#0b1220"}" stroke-width="{3 if big else 4}"/>'
                    + (f'<circle cx="{x:.1f}" cy="{y}" r="12.5" fill="none" stroke="{col}" stroke-width="3"/>' if big else ""))
                # strip-map style: labels lean away from the hub so they never collide
                ang = 35 if side < 0 else -35
                labels.append(
                    f'<text transform="translate({x + (-4 if side < 0 else 4):.1f} {y - 15}) rotate({ang})" '
                    f'font-family="{SANS}" font-size="13" font-weight="600" fill="#E6EDF3" '
                    f'text-anchor="{"end" if side < 0 else "start"}">{esc(trunc(r["name"], 17))}</text>')
        for px_ in (30, W - 160):
            pills.append(
                f'<g transform="translate({px_} {y - 15})"><rect width="130" height="30" rx="15" fill="{col}"/>'
                f'<rect x="7" y="6" width="22" height="18" rx="4" fill="#0b1220" opacity=".85"/>'
                f'<text x="18" y="19.5" font-family="{MONO}" font-size="10.5" font-weight="700" fill="#fff" text-anchor="middle">{esc(LANG_ABBR.get(lang, lang[:2]))}</text>'
                f'<text x="37" y="20" font-family="{MONO}" font-size="12.5" font-weight="700" fill="#0b1220" letter-spacing=".5">{esc(trunc(lang.upper(), 11))}</text></g>')

    today = dt.date.today().isoformat()
    body = f"""<defs>
<radialGradient id="mbg" cx="50%" cy="0%" r="90%"><stop offset="0" stop-color="#15213a"/><stop offset="1" stop-color="#0b1220"/></radialGradient>
<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#fff" opacity=".05"/></pattern>
<clipPath id="av"><circle cx="{hx}" cy="{hy}" r="{hr - 6}"/></clipPath>
</defs>
<rect width="{W}" height="{H}" rx="18" fill="url(#mbg)"/>
<rect width="{W}" height="{H}" rx="18" fill="url(#dots)"/>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="18" fill="none" stroke="#24324d"/>
<text x="40" y="56" font-family="{MONO}" font-size="13" font-weight="700" fill="#7CFF9B" letter-spacing="3">{esc(USER.upper())} TRANSIT · SYSTEM MAP</text>
<text x="40" y="94" font-family="{SANS}" font-size="30" font-weight="800" fill="#fff" letter-spacing="-.5">Every project, mapped by the language it runs on</text>
<text x="40" y="122" font-family="{SANS}" font-size="14" fill="#8B9BB4">Lines are languages · stops are public repos · ringed stops are featured below</text>
{''.join(tracks)}{''.join(stops)}{''.join(labels)}{''.join(pills)}
<circle cx="{hx}" cy="{hy}" r="{hr + 4}" fill="#0b1220"/>
<circle cx="{hx}" cy="{hy}" r="{hr}" fill="#fff"/>
<image x="{hx - hr + 6}" y="{hy - hr + 6}" width="{2 * hr - 12}" height="{2 * hr - 12}" clip-path="url(#av)" href="data:image/png;base64,{avatar}" xlink:href="data:image/png;base64,{avatar}"/>
<rect x="{hx - 52}" y="{hy + hr + 10}" width="104" height="26" rx="13" fill="#0b1220" stroke="#fff" stroke-width="2"/>
<text x="{hx}" y="{hy + hr + 28}" font-family="{MONO}" font-size="13" font-weight="700" fill="#fff" text-anchor="middle">@{esc(USER)}</text>
<text x="{W - 40}" y="{H - 24}" font-family="{MONO}" font-size="11" fill="#5d6d88" text-anchor="end">map updated {today}</text>
"""
    return svg(W, H, body, f"Metro map of {USER}'s repositories, one line per language")


# --------------------------------------------------------------------------- 3. Station cards
def card_svg(i: int, r) -> str:
    W, H = 440, 200
    lang = line_of(r) or "Code"
    col = color_for(lang)
    desc = wrap(r["description"] or "No description yet.", 54, 3)
    total = sum(r["languages"].values()) or 1
    segs, x = [], 28
    bar_w = 230
    for k, (ln, v) in enumerate(sorted(r["languages"].items(), key=lambda kv: -kv[1])):
        w = bar_w * v / total
        if w < 2:
            continue
        segs.append(f'<rect x="{x:.1f}" y="166" width="{max(w - 2, 1):.1f}" height="8" rx="2" fill="{color_for(ln, k + 1)}"/>')
        x += w
    mix = " · ".join(f"{ln} {round(100 * v / total)}%" for ln, v in sorted(r["languages"].items(), key=lambda kv: -kv[1])[:2])
    body = f"""<defs><clipPath id="c"><rect width="{W}" height="{H}" rx="14"/></clipPath></defs>
<g clip-path="url(#c)"><rect width="{W}" height="{H}" fill="#0f1729"/><rect width="{W}" height="7" fill="{col}"/></g>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="none" stroke="#24324d"/>
<circle cx="41" cy="42" r="13" fill="{col}"/>
<text x="41" y="46.5" font-family="{MONO}" font-size="11" font-weight="800" fill="#fff" text-anchor="middle">{esc(LANG_ABBR.get(lang, lang[:2]))}</text>
<text x="64" y="47" font-family="{MONO}" font-size="12" font-weight="700" fill="{col}" letter-spacing="2">STATION {i:02d} · {esc(lang.upper())} LINE</text>
<text x="28" y="88" font-family="{SANS}" font-size="25" font-weight="800" fill="#fff">{esc(trunc(r["name"], 26))}</text>
{''.join(f'<text x="28" y="{114 + k * 18}" font-family="{SANS}" font-size="13.5" fill="#9FB0C8">{esc(s)}</text>' for k, s in enumerate(desc))}
{''.join(segs)}
<text x="28" y="192" font-family="{MONO}" font-size="10.5" fill="#6B7C99">{esc(mix)}</text>
<text x="{W - 26}" y="174" font-family="{MONO}" font-size="12" font-weight="700" fill="{col}" text-anchor="end">VIEW REPO →</text>
<text x="{W - 26}" y="192" font-family="{MONO}" font-size="10.5" fill="#6B7C99" text-anchor="end">★ {r["stargazers_count"]} · {month(r["pushed_at"])}</text>
"""
    return svg(W, H, body, f"{r['name']}: {r['description'] or ''}")


# --------------------------------------------------------------------------- 4. Broadcast log
def log_svg(cal) -> str:
    W, H = 900, 300
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    cur, longest = streaks(days)
    recent = days[-26 * 7:]
    # pad so the grid starts on a Sunday column like GitHub's
    first = dt.date.fromisoformat(recent[0]["date"])
    pad = (first.weekday() + 1) % 7
    cells = [None] * pad + recent
    nz = sorted(d["contributionCount"] for d in recent if d["contributionCount"])
    q = [nz[int(len(nz) * f)] if nz else 1 for f in (.25, .5, .75)]
    shades = ["#16402a","#2a7a43", "#47b866", "#73e391", "#b6ffc8"]

    def lvl(c):
        if not c:
            return 0
        return 1 + sum(c > t for t in q)

    sx, sy, sw, sh = 34, 34, 832, 232
    gx, gy, cs = sx + 36, sy + 74, 17
    grid = []
    for k, d in enumerate(cells):
        if d is None:
            continue
        col, row = divmod(k, 7)
        grid.append(f'<rect x="{gx + col * (cs + 3)}" y="{gy + row * (cs + 3)}" width="{cs}" height="{cs}" rx="2" fill="{shades[lvl(d["contributionCount"])]}"/>')
    busiest = max(days, key=lambda d: d["contributionCount"])
    stat_x = sx + 620
    stats = [("THIS YEAR", str(cal["totalContributions"])), ("CURRENT STREAK", f"{cur} D"),
             ("LONGEST STREAK", f"{longest} D"), ("BEST DAY", f"{busiest['contributionCount']}")]
    stat_svg = "".join(vt(stat_x, sy + 70 + k * 42, lab, 20, PHOSPHOR_DIM) + vt(sx + sw - 34, sy + 72 + k * 42, val, 32, PHOSPHOR, "end")
                       for k, (lab, val) in enumerate(stats))
    months, last = [], None
    for k, d in enumerate(cells):
        if d is None or k % 7:
            continue
        m = dt.date.fromisoformat(d["date"]).strftime("%b").upper()
        if m != last:
            months.append(vt(gx + (k // 7) * (cs + 3), gy - 10, m, 18, PHOSPHOR_DIM))
            last = m
    css = f"""<style>{font_face()}
.roll{{animation:roll 7s linear infinite}}@keyframes roll{{from{{transform:translateY(0)}}to{{transform:translateY({sh + 80}px)}}}}
.cur{{animation:blink 1s steps(1) infinite}}@keyframes blink{{50%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.roll,.cur{{animation:none}}}}</style>"""
    body = f"""{css}<defs>{CRT_DEFS}<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="22"/></clipPath></defs>
<rect width="{W}" height="{H}" rx="18" fill="url(#wood)"/>
<rect width="{W}" height="{H}" rx="18" fill="#000" filter="url(#grain)"/>
<rect x="20" y="20" width="{W - 40}" height="{H - 40}" rx="30" fill="#151515"/>
<g clip-path="url(#screen)">
<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#crt)"/>
<g filter="url(#glow)">
{vt(sx + 36, sy + 34, "BROADCAST LOG · LAST 26 WEEKS", 26)}
{vt(sx + sw - 34, sy + 34, "CH 99", 26, PHOSPHOR_DIM, "end")}
{''.join(months)}{''.join(grid)}{stat_svg}
{vt(sx + 36, sy + sh - 16, f"> tuning in to @{USER} daily", 20, PHOSPHOR_DIM)}<rect class="cur" x="{sx + 36 + 0.4 * 20 * (len(USER) + 23)}" y="{sy + sh - 30}" width="9" height="16" fill="{PHOSPHOR_DIM}"/>
</g>
{crt_overlay(sx, sy, sw, sh, 22)}
</g>
"""
    return svg(W, H, body, f"{USER}: contribution activity for the last 26 weeks")


# --------------------------------------------------------------------------- README
def readme(repos) -> str:
    by_name = {r["name"]: r for r in repos}
    feats = [by_name[f["repo"]] for f in CONFIG["featured"] if f["repo"] in by_name]
    cards = []
    for k in range(0, len(feats), 2):
        pair = feats[k:k + 2]
        cards.append("<p align=\"center\">\n" + "\n".join(
            f'  <a href="{r["html_url"]}"><img src="assets/cards/{r["name"]}.svg" width="49%" alt="{esc(r["name"])}: {esc(r["description"] or "")}"></a>'
            for r in pair) + "\n</p>")
    links = " · ".join(f'<a href="{l["url"]}"><b>{esc(l["label"])}</b></a>' for l in CONFIG["links"])
    others = sorted((r for r in repos if r["name"] not in {f["repo"] for f in CONFIG["featured"]}),
                    key=lambda r: r["pushed_at"], reverse=True)
    other_rows = "\n".join(f"| [{r['name']}]({r['html_url']}) | {line_of(r) or '—'} | {r['description'] or ''} |" for r in others)
    return f"""<!-- Generated by scripts/generate.py. Edit config.json, not this file. -->
<div align="center">

<img src="assets/tv.svg" width="100%" alt="{esc(CONFIG['name'])}: a retro TV cycling through featured projects">

{esc(CONFIG['about'])}

{links}

<br>

<img src="assets/metro.svg" width="100%" alt="Metro map of my repositories: each line is a language, each stop a project">

</div>

### 🚉 Featured stations

{chr(10).join(cards)}

<details>
<summary><b>More stops on the line</b></summary>

| Repo | Line | About |
|---|---|---|
{other_rows}

</details>

<div align="center">
<br>
<img src="assets/broadcast.svg" width="100%" alt="Contribution activity for the last 26 weeks">

<sub>Graphics regenerate daily from live GitHub data via GitHub Actions.</sub>
</div>
"""


def main():
    user, repos, cal, avatar = fetch()
    by_name = {r["name"]: r for r in repos}
    missing = [f["repo"] for f in CONFIG["featured"] if f["repo"] not in by_name]
    if missing:
        print("warning: featured repos not found / not public:", ", ".join(missing), file=sys.stderr)
    (ASSETS / "cards").mkdir(parents=True, exist_ok=True)
    for old in (ASSETS / "cards").glob("*.svg"):
        old.unlink()
    (ASSETS / "tv.svg").write_text(tv_svg(user, repos, cal))
    (ASSETS / "metro.svg").write_text(metro_svg(repos, avatar))
    (ASSETS / "broadcast.svg").write_text(log_svg(cal))
    for i, f in enumerate((f for f in CONFIG["featured"] if f["repo"] in by_name), 1):
        (ASSETS / "cards" / f"{f['repo']}.svg").write_text(card_svg(i, by_name[f["repo"]]))
    (ROOT / "README.md").write_text(readme(repos))
    print(f"generated: {len(repos)} repos, {cal['totalContributions']} contributions")


if __name__ == "__main__":
    main()
