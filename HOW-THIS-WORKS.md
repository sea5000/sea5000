# Profile README generator

`README.md` and everything in `assets/` are generated, so don't edit them by hand.

- **Edit `config.json`**: name, TV ident lines, the about text, links, which repos are featured
  (and their short TV blurbs), and repos to hide.
  `line_overrides` moves a repo onto a different line, e.g. `{"LTDS": "Python"}`.
- **Regenerate locally**: `python3 scripts/generate.py` (uses `gh auth token`, or `$GITHUB_TOKEN`).
- **Automatic refresh**: `.github/workflows/refresh.yml` reruns it daily and whenever config or the
  script changes on `main`, then commits any changes.

Pieces:
| File | What it is |
|---|---|
| `assets/tv.svg` | Retro TV header, cycles through featured projects with static between channels |
| `assets/metro.svg` | Metro map: one line per language, one stop per public repo, all through the `@sea5000` hub |
| `assets/cards/*.svg` | "Station" card per featured repo, with its language mix |
| `assets/broadcast.svg` | CRT "broadcast log" of the last 26 weeks of contributions plus streaks |

Everything shares one look: green phosphor CRT screens in wooden cabinets. Because the map is
monochrome, metro lines are told apart by pattern (L1 solid, L2 double rail, L3 dashed, L4 dotted,
L5 thin), ordered by how many repos each language has. Edit `LINE_STYLES` in the script to change them.

The pixel font is VT323 (SIL OFL, see `fonts/OFL.txt`), subset and embedded in the SVGs because
GitHub blocks external font loading in images.
