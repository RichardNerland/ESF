"""Static Atlas-style site for the backtest pilot (PRD section 9.7), v0.

One page per pilot family plus an index, generated from the backtest Parquet tables into
data/site/. Plain HTML + inline SVG + a few lines of JS for hover; no build step, no
dependencies. Each family page:
  - headline counts (attempts, ended in failure, booms, estimated unseen attempts);
  - "who boomed": world share of the family's upgraded exports for the top boomers, by year;
  - "what predicted it": boom rate lift for each a-priori screen (PRD 9.5 calibration);
  - the attempts log, each attempt with its screens at start_year - 1 and the +10y outcome.
Quotes are not shown: the site only links each attempt's sources.
"""

from __future__ import annotations

import html
import json
import logging
from pathlib import Path

import polars as pl

from esf.backtest.outcomes import load_families
from esf.config import paths, settings

log = logging.getLogger(__name__)

SERIES = ["--series-1", "--series-2", "--series-3", "--series-4"]
FAILED = ("discontinued", "cancelled", "closed", "never_built")

CSS = """
.viz-root { color-scheme: light; --surface-1:#ffffff; --surface-2:#f6f6f4; --text-primary:#191919;
  --text-secondary:#666666; --grid:#e4e4e4; --series-1:#257de0; --series-2:#f47230;
  --series-3:#00b894; --series-4:#f2a600; --ref:#999999; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) .viz-root {
  color-scheme: dark; --surface-1:#191919; --surface-2:#222222; --text-primary:#efefef;
  --text-secondary:#9c9c9c; --grid:#333333; --series-1:#338ced; --series-2:#e76624;
  --series-3:#00a888; --series-4:#d28e05; --ref:#777777; } }
body { margin:0; font:15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
.viz-root { background:var(--surface-1); color:var(--text-primary); min-height:100vh; }
main { max-width:1040px; margin:0 auto; padding:32px 24px 64px; }
h1 { font-size:28px; margin:0 0 4px; } h2 { font-size:19px; margin:40px 0 4px; }
h3 { font-size:15px; margin:20px 0 4px; font-weight:600; }
.sub, .note { color:var(--text-secondary); } .note { font-size:13px; }
nav a { margin-right:16px; color:var(--text-primary); }
.tiles { display:flex; gap:16px; flex-wrap:wrap; margin:24px 0; }
.tile { background:var(--surface-2); border-radius:8px; padding:14px 18px; min-width:160px; }
.tile b { display:block; font-size:28px; font-variant-numeric:tabular-nums; }
.tile span { color:var(--text-secondary); font-size:13px; }
svg text { fill:var(--text-secondary); font-size:12px; }
svg .lbl { fill:var(--text-primary); }
.legend { display:flex; gap:16px; font-size:13px; margin:8px 0; }
.legend i { display:inline-block; width:12px; height:3px; margin-right:6px; vertical-align:middle; }
.tip { position:absolute; pointer-events:none; background:var(--surface-1); color:var(--text-primary);
  border:1px solid var(--grid); border-radius:6px; padding:6px 10px; font-size:13px; display:none;
  box-shadow:0 2px 8px rgba(0,0,0,.12); }
table { border-collapse:collapse; width:100%; font-size:13px; font-variant-numeric:tabular-nums; }
th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--grid); vertical-align:top; }
th { color:var(--text-secondary); font-weight:600; cursor:pointer; }
.chart { position:relative; }
"""

TIP_JS = """
document.querySelectorAll('.chart').forEach(function (box) {
  var tip = box.querySelector('.tip'), data = JSON.parse(box.dataset.points || 'null');
  box.querySelectorAll('[data-tip]').forEach(function (el) {
    el.addEventListener('mousemove', function (e) { show(e, el.dataset.tip); });
    el.addEventListener('mouseleave', function () { tip.style.display = 'none'; });
  });
  var hit = box.querySelector('.hit'); if (!hit || !data) return;
  var cross = box.querySelector('.cross');
  hit.addEventListener('mousemove', function (e) {
    var r = hit.getBoundingClientRect(), f = (e.clientX - r.left) / r.width;
    var i = Math.max(0, Math.min(data.years.length - 1, Math.round(f * (data.years.length - 1))));
    var x = data.x0 + i * data.dx; cross.setAttribute('x1', x); cross.setAttribute('x2', x);
    cross.style.display = '';
    show(e, '<b>' + data.years[i] + '</b><br>' + data.series.map(function (s) {
      return s.name + ': ' + s.values[i].toFixed(1) + '%'; }).join('<br>'));
  });
  hit.addEventListener('mouseleave', function () { tip.style.display = 'none'; cross.style.display = 'none'; });
  function show(e, text) {
    var r = box.getBoundingClientRect(); tip.innerHTML = text; tip.style.display = 'block';
    tip.style.left = (e.clientX - r.left + 14) + 'px'; tip.style.top = (e.clientY - r.top + 14) + 'px';
  }
});
document.querySelectorAll('table.sortable th').forEach(function (th, col) {
  th.addEventListener('click', function () {
    var tb = th.closest('table').tBodies[0], rows = Array.from(tb.rows), asc = th.dataset.asc !== '1';
    rows.sort(function (a, b) {
      var x = a.cells[col].dataset.v || a.cells[col].textContent, y = b.cells[col].dataset.v || b.cells[col].textContent;
      var nx = parseFloat(x), ny = parseFloat(y);
      var c = (!isNaN(nx) && !isNaN(ny)) ? nx - ny : x.localeCompare(y);
      return asc ? c : -c; });
    th.dataset.asc = asc ? '1' : '0'; rows.forEach(function (r) { tb.appendChild(r); });
  });
});
"""


def esc(v) -> str:
    return html.escape("" if v is None else str(v))


def nice_ticks(v: float) -> list[float]:
    """Gridline values 0..top: a round tick (1, 2, 2.5 or 5 x 10^k) about v/5, top the first
    tick at or above v. Four to six lines, and the top hugs the data."""
    v = v if v > 0 else 1.0
    tick = next(s * m for m in (0.001, 0.01, 0.1, 1, 10, 100, 1000)
                for s in (1, 2, 2.5, 5) if s * m >= v / 5)
    n = max(1, -(-round(v / tick, 9) // 1))
    return [tick * i for i in range(int(n) + 1)]


def nice_max(v: float) -> float:
    return nice_ticks(v)[-1]


def line_chart(years: list[int], series: list[tuple[str, list[float]]], title: str) -> str:
    """World-share lines (values in %), direct end labels, legend, crosshair tooltip."""
    w, h, left, right, top, bottom = 960, 300, 48, 120, 12, 28
    pw, ph = w - left - right, h - top - bottom
    ymax = nice_max(max((max(v) for _, v in series), default=1.0) or 1.0)

    dx = pw / max(len(years) - 1, 1)
    x = lambda i: left + i * dx
    y = lambda v: top + ph - v / ymax * ph
    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{esc(title)}">']
    for v in nice_ticks(ymax):
        parts.append(f'<line x1="{left}" x2="{left + pw}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
                     f'stroke="var(--grid)" stroke-width="1"/>'
                     f'<text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v:g}%</text>')
    for i, yr in enumerate(years):
        if yr % 5 == 0:
            parts.append(f'<text x="{x(i):.1f}" y="{h - 8}" text-anchor="middle">{yr}</text>')
    ends = []
    for k, (name, vals) in enumerate(series):
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
        parts.append(f'<polyline points="{pts}" fill="none" stroke="var({SERIES[k]})" '
                     f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        ends.append([y(vals[-1]), name])
    ends.sort()
    for i in range(1, len(ends)):                  # keep end labels at least 14px apart
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 14)
    for ly, name in ends:
        parts.append(f'<text class="lbl" x="{left + pw + 8}" y="{ly + 4:.1f}">{esc(name)}</text>')
    parts.append(f'<line class="cross" x1="0" x2="0" y1="{top}" y2="{top + ph}" '
                 f'stroke="var(--ref)" stroke-width="1" style="display:none"/>')
    parts.append(f'<rect class="hit" x="{left}" y="{top}" width="{pw}" height="{ph}" '
                 f'fill="transparent"/></svg>')
    points = {"years": years, "x0": left, "dx": dx,
              "series": [{"name": n, "values": v} for n, v in series]}
    legend = "".join(f'<span><i style="background:var({SERIES[k]})"></i>{esc(n)}</span>'
                     for k, (n, _) in enumerate(series))
    return (f'<div class="legend">{legend}</div><div class="chart" data-points="'
            f'{esc(json.dumps(points))}">{"".join(parts)}<div class="tip"></div></div>')


def lift_bars(rows: list[dict]) -> str:
    """Horizontal bars: boom-rate lift per screen, reference line at 1 (the base rate)."""
    w, bar, gap, left = 960, 22, 14, 260
    h = len(rows) * (bar + gap) + 30
    vmax = nice_max(max([r["lift"] or 0 for r in rows] + [2]))
    sx = lambda v: left + v / vmax * (w - left - 80)
    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Boom-rate lift">']
    for i, r in enumerate(rows):
        yy = i * (bar + gap) + 8
        lift = r["lift"] or 0
        tip = (f'{esc(r["label"])}<br>boom rate {r["boom_rate"] * 100:.1f}% vs base '
               f'{r["base_rate"] * 100:.1f}%<br>{r["n_booms"]} booms in '
               f'{r["n_country_years"]} country-years')
        parts.append(f'<text class="lbl" x="{left - 10}" y="{yy + 15}" text-anchor="end">'
                     f'{esc(r["label"])}</text>')
        parts.append(f'<rect x="{left}" y="{yy}" width="{max(sx(lift) - left, 1):.1f}" '
                     f'height="{bar}" rx="4" fill="var(--series-1)" data-tip="{esc(tip)}"/>')
        parts.append(f'<text x="{sx(lift) + 6:.1f}" y="{yy + 15}">{lift:.1f}×</text>')
    parts.append(f'<line x1="{sx(1):.1f}" x2="{sx(1):.1f}" y1="0" y2="{h - 22}" '
                 f'stroke="var(--ref)" stroke-dasharray="4 3"/>'
                 f'<text x="{sx(1):.1f}" y="{h - 6}" text-anchor="middle">base rate</text></svg>')
    return f'<div class="chart">{"".join(parts)}<div class="tip"></div></div>'


def page(title: str, body: str, families: list[str]) -> str:
    nav = '<a href="index.html">Overview</a>' + "".join(
        f'<a href="{f}.html">{f.title()}</a>' for f in families)
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(title)}</title><style>{CSS}</style></head>'
            f'<body class="viz-root"><main><nav>{nav}</nav>{body}</main>'
            f'<script>{TIP_JS}</script></body></html>')


SCREEN_LABELS = {"feedstock": "Raw-material exporter (≥1% of world)",
                 "nascent": "Already exports a little (0.05–1%)",
                 "peers": "Regional peers hold ≥5%"}


def family_page(family: str, t: dict[str, pl.DataFrame]) -> str:
    att = t["attempts"].filter(pl.col("family") == family)
    n_failed = att.filter(pl.col("ended").is_in(FAILED)).height
    booms = t["booms"].filter((pl.col("family") == family) & (pl.col("role") != "raw")
                              & ~pl.col("iso3").is_in(t["hubs"]))
    big, grew = booms.filter(pl.col("boom_t10")), booms.filter(pl.col("grow_t10"))
    since = t["first_year"][family]
    surv = t["survivorship"].filter(pl.col("family") == family)
    unseen = (surv.filter(pl.col("estimable"))
                  .select((pl.col("n_hat") - pl.col("observed")).sum()).item() or 0)
    big_lbl = f"countries with a big export boom since {since} (≥1% of world within 10y)"
    grow_lbl = f"countries with a growth boom since {since} (2× share, ≥$100M, within 10y)"
    unseen_lbl = "attempts no list recorded (rough capture–recapture estimate, wide error)"
    tiles = [(big.height, big_lbl), (grew.height, grow_lbl)]
    if att.height:
        tiles = [(att.height, "documented attempts"), (n_failed, "ended in failure"), *tiles,
                 (f"≥{unseen:.0f}", unseen_lbl)]
    body = [(f'<h1>{family.title()}</h1><p class="sub">Who tried to build an export industry, '
            f'what the a-priori screens said at the time, and what happened.</p>'),
            '<div class="tiles">' + "".join(f'<div class="tile"><b>{esc(v)}</b><span>{esc(k)}'
                                            f'</span></div>' for v, k in tiles) + "</div>"]
    # who boomed
    fam = t["family_exports"].filter((pl.col("family") == family) & (pl.col("role") != "raw"))
    shares = fam.group_by("iso3", "year").agg(pl.col("world_share").sum()).sort("year")
    top = (booms.join(shares.group_by("iso3").agg(pl.col("world_share").max().alias("peak")),
                      on="iso3").sort("peak", descending=True)["iso3"].unique(maintain_order=True)
           .head(4).to_list())
    years = sorted(shares["year"].unique().to_list())
    if top:
        series = []
        for iso3 in top:
            s = dict(shares.filter(pl.col("iso3") == iso3).select("year", "world_share").iter_rows())
            series.append((t["names"].get(iso3, iso3), [100 * s.get(yr, 0.0) for yr in years]))
        body.append('<h2>Who boomed</h2><p class="note">World share of the family\'s processed '
                    f'exports ({t["classification"][family].upper()}), for the largest booming '
                    'countries (either definition).</p>')
        body.append(line_chart(years, series, f"{family} world share"))
    # what predicted it
    cal = t["calibration"].filter((pl.col("family") == family) & (pl.col("value") == "True")
                                  & (pl.col("horizon") == 10))
    role = "upgraded" if (cal["role"] == "upgraded").any() else cal["role"].first()
    cal = cal.filter(pl.col("role") == role)
    if cal.height:
        body.append('<h2>What the screens predicted</h2><p class="note">Boom rate within 10 '
                    'years among country-years that passed each screen, relative to all '
                    'country-years not yet big. Base years overlap, so counts overstate the '
                    f'independent evidence. Trade data starts in {since}, so base years run '
                    f'from {since} to 10 years before the latest data.</p>')
        for definition, title in (("big", "Big boom: ≥1% of world exports and ≥3× its share"),
                                  ("growth", "Growth boom: ≥2× its share and ≥$100M")):
            rows = [{**r, "label": SCREEN_LABELS.get(r["screen"], r["screen"])}
                    for r in cal.filter(pl.col("definition") == definition)
                                .unique("screen", maintain_order=True).iter_rows(named=True)]
            if rows:
                body.append(f'<h3>{esc(title)}</h3>')
                body.append(lift_bars(rows))
    # attempts
    sc = t["attempt_screens"].filter(pl.col("family") == family)
    sc = sc.group_by("attempt_id").agg(pl.col("n_screens").max(), pl.col("boom_t10").any(),
                                       pl.col("grow_t10").any())
    att = att.join(sc, on="attempt_id", how="left").sort("start_year", nulls_last=True)
    head = ["Attempt", "Country", "Start", "Stage reached", "Ended", "Screens passed (t−1)",
            "Big boom by +10y", "Growth boom by +10y", "Sources"]
    trs = []
    for r in att.iter_rows(named=True):
        yn = {True: "yes", False: "no", None: "—"}
        trs.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in [
            r["company"], t["names"].get(r["country_iso3"], r["country_iso3"]), r["start_year"],
            r["stage_reached"], r["ended"] or "", "" if r["n_screens"] is None else r["n_screens"],
            yn[r["boom_t10"]], yn[r["grow_t10"]], r["source_types"]]) + "</tr>")
    if att.height == 0:
        body.append('<h2>The attempts log</h2><p class="note">Attempts are logged under the '
                    'broader family (cashew attempts sit under Nuts), whose HS92 series covers '
                    'the years before 2012.</p>')
        return "".join(body)
    body.append(f'<h2>The attempts log</h2><p class="note">{att.height} attempts from DFI '
                'commitment lists, operators named in reports, and targeted searches. Click a '
                'column to sort.</p><table class="sortable"><thead><tr>'
                + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
                + "".join(trs) + "</tbody></table>")
    return "".join(body)


def run() -> Path:
    pq = paths().parquet
    read = lambda name: pl.read_parquet(pq / name / "*.parquet")
    booms = (read("backtest_outcomes")
             .group_by("iso3", "family", "role")
             .agg(pl.col("boom_t10").fill_null(False).any(), pl.col("grow_t10").fill_null(False).any())
             .filter(pl.col("boom_t10") | pl.col("grow_t10")))
    fam_x = read("backtest_family_exports")
    seed = load_families().unique("family")
    t = {"attempts": read("backtest_attempts"), "survivorship": read("backtest_survivorship"),
         "calibration": read("backtest_calibration"), "attempt_screens":
         read("backtest_attempt_screens"), "family_exports": fam_x,
         "booms": booms, "hubs": settings()["backtest"]["re_export_hubs"],
         "first_year": dict(fam_x.group_by("family").agg(pl.col("year").min()).iter_rows()),
         "classification": dict(seed.select("family", "classification").iter_rows()),
         "names": dict(read("dim_geography").select("iso3", "short_name").iter_rows())}
    families = sorted(t["calibration"]["family"].unique().to_list())
    out = paths().data / "site"
    out.mkdir(parents=True, exist_ok=True)
    for fam in families:
        (out / f"{fam}.html").write_text(page(f"{fam.title()} — export attempts",
                                              family_page(fam, t), families))
    index = ('<h1>Export attempts atlas (pilot)</h1><p class="sub">A backtest of a-priori '
             'export-industry screens against what happened, by product family. Cashew is '
             'the HS12 split of Nuts (in shell vs kernels, 2012+).</p>'
             + "".join(f'<h2><a href="{f}.html">{f.title()}</a></h2>' for f in families))
    (out / "index.html").write_text(page("Export attempts atlas", index, families))
    log.info("site: %d pages in %s", len(families) + 1, out)
    return out
