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
import time
import urllib.error
import sys
import urllib.request
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CONFIG = json.loads((ROOT / "config.json").read_text())
USER = CONFIG["username"]

MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"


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
    for attempt in range(4):                       # retry transient network errors
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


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
    with urllib.request.urlopen(user["avatar_url"] + "&s=40", timeout=30) as r:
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


def desc_of(repo) -> str:
    """Repo description (config override wins), with em/en dashes swept to middots."""
    d = CONFIG.get("descriptions", {}).get(repo["name"]) or repo["description"] or ""
    for dash in (" \u2014 ", " \u2013 ", "\u2014", "\u2013"):
        d = d.replace(dash, " · " if dash.startswith(" ") else ", ")
    return " ".join(d.split())


def stars(repo, sep=" · ") -> str:
    """Star count only when there is something to show."""
    return f"★ {repo['stargazers_count']}{sep}" if repo["stargazers_count"] else ""


def line_of(repo) -> str | None:
    return CONFIG["line_overrides"].get(repo["name"]) or repo["language"]


def month(iso: str) -> str:
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %Y")


# Pixel text is drawn from VT323 glyph outlines (fonts/vt323-glyphs.json) rather than an embedded
# web font: browsers can rasterize an SVG <img> before its font decodes and show blank text.
_FONT = json.loads((ROOT / "fonts/vt323-glyphs.json").read_text())
GLYPHS: dict[str, str] = _FONT["glyphs"]
ADV = _FONT["advance"]
GLYPHS.update({                                   # symbols VT323 lacks, drawn on its 40-unit grid
    "▶": "M60 40L60 520L340 280Z",
    "→": "M40 240H240V120L360 280L240 440V320H40Z",
    "█": "M0 -120H400V640H0Z",
    "★": "M200 80L247 215L390 218L276 305L317 442L200 360L83 442L124 305L10 218L153 215Z",
})
_USED: set[str] = set()


def svg(w: int, h: int, body: str, title: str) -> str:
    defs = "".join(f'<path id="g{ord(c)}" d="{GLYPHS[c]}"/>' for c in sorted(_USED))
    _USED.clear()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{esc(title)}">'
            f"<title>{esc(title)}</title><defs>{defs}</defs>{body}</svg>\n")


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


def vt(x, y, s, size, fill=PHOSPHOR, anchor="start", rotate=0) -> str:
    """Pixel-font text as glyph <use>s; monospaced, so layout is exact."""
    k = size / 1000
    width = len(s) * ADV * k
    dx = {"start": 0, "middle": -width / 2, "end": -width}[anchor]
    uses = []
    for i, ch in enumerate(s):
        if ch == " ":
            continue
        ch = ch if ch in GLYPHS else "?"
        _USED.add(ch)
        uses.append(f'<use href="#g{ord(ch)}" xlink:href="#g{ord(ch)}" x="{i * ADV}"/>')
    rot = f" rotate({rotate})" if rotate else ""
    return (f'<g transform="translate({x:.1f} {y:.1f}){rot} translate({dx:.1f} 0) scale({k:.4f} {-k:.4f})" '
            f'fill="{fill}">{"".join(uses)}</g>')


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
        desc = wrap(f.get("tv") or desc_of(r), 38, 3)
        lang = (line_of(r) or "code").upper()
        chans.append(
            vt(px, sy + 44, "NOW SHOWING", 24, PHOSPHOR_DIM) + vt(sx + sw - 30, sy + 44, f"CH {i:02d}", 26, PHOSPHOR_DIM, "end")
            + vt(px, sy + 92, trunc(r["name"].upper(), 22), 50)
            + "".join(vt(px, sy + 132 + k * 30, s, 27) for k, s in enumerate(desc))
            + vt(px, sy + sh - 28, f"▶ {lang}  ·  {stars(r, '  ·  ')}UPDATED {month(r['pushed_at']).upper()}", 22, PHOSPHOR_DIM)
        )
    groups = "".join(f'<g class="ch" style="animation-delay:{i * dur - T:.2f}s">{c}</g>' for i, c in enumerate(chans))

    css = f"""<style>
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


# --------------------------------------------------------------------------- 2. Metro map (on a CRT)
# Every line is phosphor green; lines are told apart by pattern and brightness, like an old
# monochrome terminal map.
LINE_STYLES = [
    {"name": "solid",  "col": "#8CFFA8"},
    {"name": "double", "col": "#6FE08E"},
    {"name": "dashed", "col": "#B6FFC8"},
    {"name": "dotted", "col": "#5FD47F"},
    {"name": "thin",   "col": "#A4FFBA"},
]
SCREEN_BG = "#071a0d"


def metro_lines(repos) -> list[tuple[str, list]]:
    lines: dict[str, list] = {}
    for r in sorted(repos, key=lambda r: r["pushed_at"], reverse=True):
        lang = line_of(r)
        if lang:
            lines.setdefault(lang, []).append(r)
    return sorted(lines.items(), key=lambda kv: -len(kv[1]))[:len(LINE_STYLES)]


def stroke(d: str, style: dict, scale: float = 1.0) -> str:
    c, n = style["col"], style["name"]
    w = 8 * scale
    base = f'd="{d}" fill="none" stroke-linejoin="round"'
    if n == "double":
        return (f'<path {base} stroke="{c}" stroke-width="{w + 3 * scale}" stroke-linecap="round"/>'
                f'<path {base} stroke="{SCREEN_BG}" stroke-width="{3.5 * scale}" stroke-linecap="round"/>')
    if n == "dashed":
        return f'<path {base} stroke="{c}" stroke-width="{w}" stroke-dasharray="{16 * scale} {8 * scale}"/>'
    if n == "dotted":
        return f'<path {base} stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-dasharray="0 {13 * scale}"/>'
    if n == "thin":
        return f'<path {base} stroke="{c}" stroke-width="{w / 2}" stroke-linecap="round"/>'
    return f'<path {base} stroke="{c}" stroke-width="{w}" stroke-linecap="round"/>'


def bezel(W, H, sx, sy, sw, sh, rx) -> str:
    """Dark monitor housing: matte black case, green hairline, recessed screen."""
    return (f'<rect width="{W}" height="{H}" rx="18" fill="#0a0d0b"/>'
            f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="18" fill="none" stroke="{PHOSPHOR}" stroke-opacity=".22"/>'
            f'<rect x="{sx - 12}" y="{sy - 12}" width="{sw + 24}" height="{sh + 24}" rx="{rx + 8}" fill="#050605"/>'
            f'<rect x="{sx - 12}" y="{sy - 12}" width="{sw + 24}" height="{sh + 24}" rx="{rx + 8}" fill="none" stroke="#1d2a21" stroke-width="2"/>')


CRT_CSS = """
.roll{animation:roll 7s linear infinite}@keyframes roll{from{transform:translateY(0)}to{transform:translateY(%dpx)}}
.blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%%{opacity:.1}}
@media (prefers-reduced-motion:reduce){.roll,.blink{animation:none}}"""


def metro_svg(repos, avatar) -> str:
    W, H = 1000, 640
    sx, sy, sw, sh = 34, 34, 932, 572
    hx, hy, hs = 500, 384, 92                     # hub centre and size
    ordered = metro_lines(repos)
    offsets = [0, -1, 1, -2, 2]
    tiers = max(1, math.ceil((len(ordered) - 1) / 2))
    gap = min(114, 228 // tiers)
    featured = {f["repo"] for f in CONFIG["featured"]}
    left_x, right_x = 206, W - 206

    tracks, trains, stops, labels, pills = [], [], [], [], []
    for idx, (lang, rs) in enumerate(ordered):
        st = LINE_STYLES[idx]
        y = hy + offsets[idx] * gap
        dy = abs(y - hy)
        d = f"M{left_x} {y} H{hx - dy} L{hx} {hy} L{hx + dy} {y} H{right_x}"
        tracks.append(stroke(d, st))
        trains.append(
            f'<rect x="-9" y="-5" width="18" height="10" fill="#EFFFF2">'
            f'<animateMotion path="{d}" dur="{11 + idx * 2.5}s" begin="-{idx * 3}s" rotate="auto" '
            f'keyPoints="0;1;0" keyTimes="0;.5;1" calcMode="linear" repeatCount="indefinite"/></rect>')
        bend = hx - (dy if dy else hs / 2 + 6)
        half = math.ceil(len(rs) / 2)
        for side, group in ((-1, rs[:half]), (1, rs[half:])):
            a, b = left_x + 58, bend - 30
            step = (b - a) / max(len(group), 1)
            for j, r in enumerate(group):
                off = a + step * (j + 0.5)
                x = off if side < 0 else W - off
                big = r["name"] in featured
                stops.append(
                    f'<rect x="{x - 8:.1f}" y="{y - 8}" width="16" height="16" fill="{SCREEN_BG}" stroke="{PHOSPHOR}" stroke-width="3"/>'
                    + (f'<rect x="{x - 3.5:.1f}" y="{y - 3.5}" width="7" height="7" fill="{PHOSPHOR}"/>'
                       f'<rect x="{x - 13:.1f}" y="{y - 13}" width="26" height="26" fill="none" stroke="{PHOSPHOR}" stroke-width="1.5" stroke-dasharray="3 3"/>' if big else ""))
                ang = 35 if side < 0 else -35
                labels.append(vt(x + (-6 if side < 0 else 6), y - 16, trunc(r["name"].upper(), 17), 20,
                                 PHOSPHOR, "end" if side < 0 else "start", ang))
        for px_, end in ((58, left_x), (right_x + 12, None)):
            pills.append(
                f'<rect x="{px_}" y="{y - 15}" width="136" height="30" fill="{st["col"]}"/>'
                + vt(px_ + 8, y + 7, f"L{idx + 1}", 22, SCREEN_BG)
                + f'<rect x="{px_ + 32}" y="{y - 10}" width="2" height="20" fill="{SCREEN_BG}"/>'
                + vt(px_ + 40, y + 7, trunc(lang.upper(), 11), 22, SCREEN_BG))

    today = dt.date.today().isoformat()
    css = f"<style>{CRT_CSS % (sh + 80)}</style>"
    body = f"""{css}<defs>{CRT_DEFS}
<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="26"/></clipPath>
<clipPath id="av"><rect x="{hx - hs / 2 + 8}" y="{hy - hs / 2 + 8}" width="{hs - 16}" height="{hs - 16}"/></clipPath>
<filter id="phos"><feColorMatrix values=".08 .16 .03 0 0  .3 .59 .11 0 .06  .13 .26 .05 0 .01  0 0 0 1 0"/></filter>
<pattern id="grid" width="26" height="26" patternUnits="userSpaceOnUse"><rect width="2" height="2" fill="{PHOSPHOR}" opacity=".07"/></pattern>
</defs>
{bezel(W, H, sx, sy, sw, sh, 26)}
<g clip-path="url(#screen)">
<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#crt)"/>
<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#grid)"/>
<g filter="url(#glow)">
{vt(sx + 32, sy + 44, f"{USER.upper()} TRANSIT AUTHORITY · SYSTEM MAP", 24, PHOSPHOR_DIM)}
{vt(sx + sw - 32, sy + 44, "CH 03", 26, PHOSPHOR_DIM, "end")}
{vt(sx + 32, sy + 88, "EVERY PROJECT, MAPPED BY LANGUAGE", 46)}
{vt(sx + 32, sy + 116, "LINES = LANGUAGES · STOPS = REPOS · BOXED STOPS = FEATURED", 21, PHOSPHOR_DIM)}
{''.join(tracks)}{''.join(stops)}{''.join(labels)}{''.join(pills)}
{''.join(trains)}
<rect x="{hx - hs / 2 - 6}" y="{hy - hs / 2 - 6}" width="{hs + 12}" height="{hs + 12}" fill="{SCREEN_BG}"/>
<rect x="{hx - hs / 2}" y="{hy - hs / 2}" width="{hs}" height="{hs}" fill="{SCREEN_BG}" stroke="{PHOSPHOR}" stroke-width="4"/>
<image x="{hx - hs / 2 + 8}" y="{hy - hs / 2 + 8}" width="{hs - 16}" height="{hs - 16}" clip-path="url(#av)" filter="url(#phos)" style="image-rendering:pixelated" image-rendering="optimizeSpeed" preserveAspectRatio="xMidYMid slice" href="data:image/png;base64,{avatar}" xlink:href="data:image/png;base64,{avatar}"/>
<rect x="{hx - 58}" y="{hy + hs / 2 + 12}" width="116" height="28" fill="{PHOSPHOR}"/>
{vt(hx, hy + hs / 2 + 33, "@" + USER.upper(), 23, SCREEN_BG, "middle")}
<g class="blink">{vt(hx, hy + hs / 2 + 66, "YOU ARE HERE", 20, PHOSPHOR, "middle")}</g>
{vt(sx + 32, sy + sh - 24, f"> MAP UPDATED {today}", 20, PHOSPHOR_DIM)}
<rect class="blink" x="{sx + 32 + 8 * 25}" y="{sy + sh - 38}" width="9" height="16" fill="{PHOSPHOR_DIM}"/>
{vt(sx + sw - 32, sy + sh - 24, f"{len(repos)} STOPS · {len(ordered)} LINES", 20, PHOSPHOR_DIM, "end")}
</g>
{crt_overlay(sx, sy, sw, sh, 26)}
</g>
"""
    return svg(W, H, body, f"Metro map of {USER}'s repositories on a CRT screen, one line per language")


# --------------------------------------------------------------------------- 3. Station cards (mini CRTs)
def card_svg(i: int, r, lines, pitch: str | None = None) -> str:
    W, H = 440, 236
    sx, sy, sw, sh = 22, 22, 396, 192
    lang = line_of(r) or "Code"
    idx = next((k for k, (ln, _) in enumerate(lines) if ln == lang), 0)
    st = LINE_STYLES[idx]
    desc = wrap(pitch or desc_of(r) or "No description yet.", 44, 3)
    langs = sorted(r["languages"].items(), key=lambda kv: -kv[1])
    total = sum(v for _, v in langs) or 1
    # pixel-block language bar: 24 blocks, brightest = main language
    blocks, shades = [], [PHOSPHOR, "#4FC36F", "#2E7D48", "#1F5432"]
    n_blocks, filled = 24, 0
    for k, (_, v) in enumerate(langs[:4]):
        cnt = round(n_blocks * v / total) if k < 3 else n_blocks - filled
        cnt = min(cnt, n_blocks - filled)
        for _ in range(cnt):
            blocks.append(f'<rect x="{sx + 22 + filled * 10}" y="{sy + 148}" width="8" height="10" fill="{shades[k]}"/>')
            filled += 1
    while filled < n_blocks:
        blocks.append(f'<rect x="{sx + 22 + filled * 10}" y="{sy + 148}" width="8" height="10" fill="#123a20"/>')
        filled += 1
    mix = " · ".join(f"{ln.upper()[:10]} {round(100 * v / total)}%" for ln, v in langs[:2])
    sample = stroke(f"M{sx + sw - 92} {sy + 22} H{sx + sw - 22}", st, .7)
    css = f"<style>{CRT_CSS % (sh + 80)}</style>"
    body = f"""{css}<defs>{CRT_DEFS}<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="16"/></clipPath></defs>
{bezel(W, H, sx, sy, sw, sh, 16)}
<g clip-path="url(#screen)">
<rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" fill="url(#crt)"/>
<g filter="url(#glow)">
{vt(sx + 22, sy + 30, f"STATION {i:02d} · L{idx + 1} {lang.upper()}", 20, PHOSPHOR_DIM)}
{sample}
{vt(sx + 22, sy + 66, trunc(r["name"].upper(), 22), 38)}
{''.join(vt(sx + 22, sy + 92 + k * 19, s, 20, PHOSPHOR) for k, s in enumerate(desc))}
{''.join(blocks)}
{vt(sx + sw - 22, sy + 158, "VIEW →", 22, PHOSPHOR, "end")}
{vt(sx + 22, sy + 180, mix, 18, PHOSPHOR_DIM)}
{vt(sx + sw - 22, sy + 180, f"{stars(r)}{month(r['pushed_at']).upper()}", 18, PHOSPHOR_DIM, "end")}
</g>
{crt_overlay(sx, sy, sw, sh, 16)}
</g>
"""
    return svg(W, H, body, f"{r['name']}: {pitch or desc_of(r)}")

# --------------------------------------------------------------------------- 4. Broadcast log
def log_svg(cal) -> str:
    W, H = 900, 300
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    active = sum(1 for d in days if d["contributionCount"])
    best_week = max(sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"])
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
    stats = [("THIS YEAR", str(cal["totalContributions"])), ("ACTIVE DAYS", str(active)),
             ("BEST WEEK", str(best_week)), ("BEST DAY", str(busiest["contributionCount"]))]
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
    css = f"""<style>
.roll{{animation:roll 7s linear infinite}}@keyframes roll{{from{{transform:translateY(0)}}to{{transform:translateY({sh + 80}px)}}}}
.cur{{animation:blink 1s steps(1) infinite}}@keyframes blink{{50%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.roll,.cur{{animation:none}}}}</style>"""
    body = f"""{css}<defs>{CRT_DEFS}<clipPath id="screen"><rect x="{sx}" y="{sy}" width="{sw}" height="{sh}" rx="22"/></clipPath></defs>
{bezel(W, H, sx, sy, sw, sh, 22)}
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
    pitches = {f["repo"]: f.get("card") for f in CONFIG["featured"]}
    cards = []
    for k in range(0, len(feats), 2):
        pair = feats[k:k + 2]
        cards.append("<p align=\"center\">\n" + "\n".join(
            f'  <a href="{r["html_url"]}"><img src="assets/cards/{r["name"]}.svg" width="49%" alt="{esc(r["name"])}: {esc(pitches.get(r["name"]) or desc_of(r))}"></a>'
            for r in pair) + "\n</p>")
    links = " · ".join(f'<a href="{l["url"]}"><b>{esc(l["label"])}</b></a>' for l in CONFIG["links"])
    others = sorted((r for r in repos if r["name"] not in {f["repo"] for f in CONFIG["featured"]}),
                    key=lambda r: r["pushed_at"], reverse=True)
    other_rows = "\n".join(f"| [{r['name']}]({r['html_url']}) | {line_of(r) or '—'} | {desc_of(r)} |" for r in others)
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
    lines = metro_lines(repos)
    for f in CONFIG["featured"]:
        for key, width, rows in (("card", 44, 3), ("tv", 38, 3)):
            if f.get(key) and wrap(f[key], width, rows)[-1].endswith("…"):
                print(f"warning: {f['repo']} {key} text is too long and gets cut off", file=sys.stderr)
    for i, f in enumerate((f for f in CONFIG["featured"] if f["repo"] in by_name), 1):
        (ASSETS / "cards" / f"{f['repo']}.svg").write_text(card_svg(i, by_name[f["repo"]], lines, f.get("card")))
    (ROOT / "README.md").write_text(readme(repos))
    print(f"generated: {len(repos)} repos, {cal['totalContributions']} contributions")


if __name__ == "__main__":
    main()
