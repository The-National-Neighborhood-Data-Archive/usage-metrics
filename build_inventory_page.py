"""
Build the public NaNDA inventory page, docs/inventory.html, from public_inventory/.

public_inventory/ holds tidy CSVs joined on study_id (datasets, authors, geographies, coverage).
They are written by nanda-inventory's export_public_inventory.py from its database/ tables
and pushed here by its monthly workflow. This script never edits them.

Outputs (both under docs/ so GitHub Pages serves them):
  docs/inventory.html                     the page: one row per published dataset, with a
                                          search box (title, author, place or state, geography, year, or DOI) and a citation for
                                          each dataset. The table is plain HTML, so it reads
                                          without JavaScript; the search and the copy buttons
                                          add to it.
  docs/inventory-data/{datasets,authors,geographies,coverage}.csv
                                          copies of the four CSVs, for download

main() also runs build_variables_page.py, which writes docs/variables.html (the variable
search) and copies variables.csv and variable_files.csv to docs/inventory-data/.

Rebuilt by .github/workflows/build-dashboard.yml whenever public_inventory/ changes on main.
"""

from __future__ import annotations

import csv
import html
import shutil
from datetime import date
from pathlib import Path

from page_parts import NAV_CSS, STATS_CSS, geo_levels_text, nav_html, stats_html

INPUT_DIR = Path("public_inventory")
OUTPUT_DIR = Path("docs")
DOWNLOAD_DIR_NAME = "inventory-data"
TABLES = ("datasets", "authors", "geographies", "coverage")
# Areas in coverage.csv, in display order (defined in nanda-inventory VOCABULARY.md).
AREAS = ["48 states and DC", "Alaska", "Hawaii", "Puerto Rico", "Other US territories"]
# Place names each area answers to in the search box, so "Colorado" finds every dataset that
# covers the 48 states, and "Guam" finds every dataset that covers the other territories.
AREA_PLACES = {
    "48 states and DC": [
        "Alabama", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware",
        "District of Columbia", "Washington, DC", "Florida", "Georgia", "Idaho", "Illinois",
        "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland",
        "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana",
        "Nebraska", "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York",
        "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania",
        "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah",
        "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
    ],
    "Other US territories": [
        "US Virgin Islands", "Guam", "American Samoa", "Northern Mariana Islands",
    ],
}

NANDA_PREFIX = "National Neighborhood Data Archive (NaNDA): "
NANDA_HOMEPAGE = "https://nanda.isr.umich.edu/"
GITHUB_REPO = "https://github.com/the-national-neighborhood-data-archive/usage-metrics"


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sort_key(title: str) -> str:
    return title.removeprefix(NANDA_PREFIX).casefold()


def years_text(start: str, end: str) -> str:
    if start and end:
        return start if start == end else f"{start}–{end}"
    return start or end or ""


def geography_text(rows: list[dict]) -> list[str]:
    """['Census Tract 2010', 'ZCTA 2020'], in a stable order, without repeats."""
    seen: list[str] = []
    for g in sorted(rows, key=lambda g: (g["geography"], g.get("vintage", ""))):
        label = " ".join(p for p in (g["geography"], g.get("vintage", "")) if p)
        if label not in seen:
            seen.append(label)
    return seen


def coverage_text(areas: list[str]) -> str:
    """'50 states and DC, Puerto Rico, other US territories': the areas, with the 48 states,
    Alaska, and Hawaii folded into "50 states and DC" when all three are there."""
    have = [a for a in AREAS if a in areas]
    # A dataset that covers only some states lists each one (nanda-inventory metadata_file.py):
    # shown as a count, '37 states and DC', with every name searchable.
    named = [a for a in areas if a not in AREAS]
    if named and "48 states and DC" not in areas:
        states = [a for a in named if a != "District of Columbia"] + \
            [a for a in ("Alaska", "Hawaii") if a in areas]
        n = len(states)
        text = f"{n} state{'s' if n != 1 else ''}"
        if "District of Columbia" in named:
            text += " and DC" if n else ""
            text = text if n else "DC"
        parts = [text]
        parts += [a if a == "Puerto Rico" else "other US territories"
                  for a in have if a in ("Puerto Rico", "Other US territories")]
        return ", ".join(parts)
    if not have:
        return ""
    parts = []
    if {"48 states and DC", "Alaska", "Hawaii"} <= set(have):
        parts.append("50 states and DC")
    else:
        parts += [a for a in have if a in ("48 states and DC", "Alaska", "Hawaii")]
    parts += [a if a == "Puerto Rico" else "other US territories"
              for a in have if a in ("Puerto Rico", "Other US territories")]
    return ", ".join(parts)


def load(input_dir: Path) -> list[dict]:
    """One record per dataset, with its authors and geographies attached, sorted by title."""
    datasets = read_csv(input_dir / "datasets.csv")
    authors = read_csv(input_dir / "authors.csv")
    geos = read_csv(input_dir / "geographies.csv")
    cov_path = input_dir / "coverage.csv"
    coverage = read_csv(cov_path) if cov_path.exists() else []

    authors_by_id: dict[str, list[tuple[int, str]]] = {}
    for a in authors:
        authors_by_id.setdefault(a["study_id"], []).append((int(a["author_order"]), a["author"]))
    geos_by_id: dict[str, list[dict]] = {}
    for g in geos:
        geos_by_id.setdefault(g["study_id"], []).append(g)
    areas_by_id: dict[str, list[str]] = {}
    for c in coverage:
        areas_by_id.setdefault(c["study_id"], []).append(c["area"])

    records = []
    for d in datasets:
        sid = d["study_id"]
        records.append({
            **d,
            "authors": [n for _, n in sorted(authors_by_id.get(sid, []))],
            "geographies": geography_text(geos_by_id.get(sid, [])),
            "geo_levels": {g["geography"] for g in geos_by_id.get(sid, []) if g["geography"]},
            # The five areas in display order, then any state names (partial coverage).
            "areas": [a for a in AREAS if a in areas_by_id.get(sid, [])]
                     + [a for a in areas_by_id.get(sid, []) if a not in AREAS],
        })
    return sorted(records, key=lambda r: sort_key(r["title"]))


STYLE = """:root {
  --nanda-blue-dark: #01528a;
  --nanda-blue-light: #1499d6;
  --bg: #ffffff;
  --surface: #ffffff;
  --text: #1a2c5b;
  --muted: #555555;
  --border: #d0d7de;
  --row-hover: #eaf4fb;
  --focus: #ff8a00;
}
* { box-sizing: border-box; }
html { overflow-x: hidden; }
body {
  font-family: 'Atkinson Hyperlegible', system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  margin: 0; background: var(--bg); color: var(--text); line-height: 1.5;
}
.page { max-width: 1200px; margin: 0 auto; padding: 1.5rem clamp(1rem, 3vw, 2rem) 2rem; }
.skip-link { position: absolute; left: -9999px; }
.skip-link:focus { position: static; display: inline-block; padding: 0.5rem 1rem;
  background: var(--nanda-blue-dark); color: #fff; margin: 0.5rem 0; }
.visually-hidden { position: absolute !important; width: 1px; height: 1px; padding: 0;
  margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
a { color: var(--nanda-blue-dark); text-decoration: underline; text-underline-offset: 2px; }
a:hover { text-decoration-thickness: 2px; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, summary:focus-visible {
  outline: 3px solid var(--focus); outline-offset: 2px; border-radius: 2px; }
header { display: flex; flex-direction: column; gap: 1.5rem; margin-bottom: 1.5rem; }
.header-logo { display: flex; justify-content: center; }
.header-logo .logo { height: 120px; width: auto; max-width: 100%; display: block; }
h1 { margin: 0; font-size: clamp(1.4rem, 2.5vw, 1.8rem); line-height: 1.2; }
.tagline { margin: 0.35rem 0 0; color: var(--muted); max-width: 70ch; }
section { border: 1px solid var(--border); border-radius: 8px; padding: 1.5rem; margin-bottom: 1.5rem; background: var(--surface); }
section h2 { margin: 0 0 1rem; font-size: 1.15rem; }
.filter-row { display: flex; align-items: center; flex-wrap: wrap; gap: 0.75rem 1rem; margin-bottom: 0.75rem; }
.filter-row label { font-weight: 700; }
.filter-row input[type="search"] { flex: 1 1 220px; min-width: 0; padding: 0.5rem 0.75rem; font: inherit;
  border: 1px solid var(--border); border-radius: 4px; color: var(--text); background: #fff; }
.filter-row select { padding: 0.45rem 0.6rem; font: inherit; border: 1px solid var(--border);
  border-radius: 4px; color: var(--text); background: #fff; }
.filter-count { margin: 0; font-size: 0.9rem; color: var(--muted); }
.table-scroll { overflow-x: auto; }
table { width: 100%; min-width: 960px; border-collapse: collapse; }
th, td { text-align: left; padding: 0.65rem 0.85rem; border-bottom: 1px solid #e6e8eb; vertical-align: top; }
th { background: #f0f3f6; font-size: 0.875rem; }
td { font-size: 0.95rem; }
col.col-title { width: 34%; }
tbody tr:hover { background: var(--row-hover); }
.title-cell { overflow-wrap: anywhere; line-height: 1.4; }
.title-cell > a { font-weight: 700; }
.title-cell p { margin: 0.3rem 0 0; }
ul.plain { list-style: none; margin: 0; padding: 0; }
.muted { color: var(--muted); }
.small { font-size: 0.85rem; }
time.small { white-space: nowrap; }
details.cite { margin-top: 0.4rem; }
details.cite summary { cursor: pointer; font-size: 0.9rem; color: var(--nanda-blue-dark); }
.citation { font-size: 0.9rem; background: #f6f8fa; border-left: 4px solid var(--nanda-blue-dark);
  padding: 0.5rem 0.75rem; margin: 0.5rem 0; }
.copy-btn { font: inherit; font-size: 0.85rem; padding: 0.3rem 0.7rem; border: 1px solid var(--nanda-blue-dark);
  border-radius: 4px; background: #fff; color: var(--nanda-blue-dark); cursor: pointer; }
.copy-btn:hover { background: var(--row-hover); }
.copy-status { font-size: 0.85rem; margin-left: 0.5rem; color: var(--muted); }
.row-hidden { display: none; }
footer { border-top: 1px solid var(--border); margin-top: 1rem; padding: 1.5rem 0 0.5rem; color: var(--muted); font-size: 0.9rem; }
footer ul { list-style: none; padding: 0; margin: 0 0 0.75rem; display: flex; flex-wrap: wrap; gap: 0.5rem 1.5rem; }
footer a { font-weight: 700; }
footer p { margin: 0; }
@media (max-width: 600px) {
  .header-logo .logo { height: 72px; }
  section { padding: 1.1rem; }
  th, td { padding: 0.5rem 0.55rem; }
}
""" + NAV_CSS + STATS_CSS


def row_html(r: dict) -> str:
    e = html.escape
    sid = e(r["study_id"])
    link = r.get("doi_url") or r.get("landing_url") or ""
    title = e(r["title"])
    title_html = f'<a href="{e(link)}">{title}</a>' if link else title
    authors = e(", ".join(r["authors"])) or '<span class="muted">Not listed</span>'
    geos = "".join(f"<li>{e(g)}</li>" for g in r["geographies"])
    geos_html = f'<ul class="plain">{geos}</ul>' if geos else '<span class="muted">Not listed</span>'
    cov = r.get("areas", [])
    cov_html = e(coverage_text(cov)) or '<span class="muted">Not listed</span>'
    years = e(years_text(r.get("years_start", ""), r.get("years_end", ""))) or \
        '<span class="muted">Not listed</span>'
    version = e(r.get("version", ""))
    vdate = r.get("version_date", "")
    vdate_html = f'<br><time class="muted small" datetime="{e(vdate)}">{e(vdate)}</time>' if vdate else ""
    doi = r.get("doi", "")
    doi_html = f'<p class="small">DOI: <a href="{e(r.get("doi_url", ""))}">{e(doi)}</a></p>' if doi else ""
    start, end = r.get("years_start", ""), r.get("years_end", "")
    # Coverage is searchable by each area name ("Alaska", "Puerto Rico", "territories"), by
    # the shown text ("50 states"), and by each state or territory in an area ("Colorado").
    places = " ".join(p for a in cov for p in AREA_PLACES.get(a, []))
    search_text = " ".join([r["title"], " ".join(r["authors"]), " ".join(r["geographies"]),
                            " ".join(cov), coverage_text(cov), places,
                            years_text(start, end), doi, r["study_id"]]).casefold()
    span = (f' data-start="{e(start or end)}" data-end="{e(end or start)}"'
            if (start or end).isdigit() and (end or start).isdigit() else "")
    return f"""<tr data-search="{e(search_text)}"{span}>
  <td class="title-cell">{title_html}{doi_html}
    <details class="cite">
      <summary>How to cite<span class="visually-hidden"> {title}</span></summary>
      <p id="cite-{sid}" class="citation">{e(r.get("citation", ""))}</p>
      <button type="button" class="copy-btn" data-target="cite-{sid}">Copy citation</button>
      <span class="copy-status" role="status" aria-live="polite"></span>
    </details>
  </td>
  <td>{authors}</td>
  <td>{years}</td>
  <td>{geos_html}</td>
  <td>{cov_html}</td>
  <td>{version}{vdate_html}</td>
</tr>"""


def summary_tiles(records: list[dict]) -> list[tuple[str, str, str]]:
    """(label, value, note) for the tiles above the table."""
    levels = set().union(*(r.get("geo_levels", set()) for r in records)) if records else set()
    starts = [int(r["years_start"]) for r in records if r.get("years_start", "").isdigit()]
    ends = [int(r["years_end"]) for r in records if r.get("years_end", "").isdigit()]
    years = years_text(str(min(starts)) if starts else "", str(max(ends)) if ends else "")
    return [
        ("Published datasets", f"{len(records):,}", ""),
        ("Geography levels", str(len(levels)), geo_levels_text(levels)),
        ("Years covered", years or "Not listed", "earliest to latest data year"),
    ]


def page_html(records: list[dict], built: str) -> str:
    e = html.escape
    rows = "\n".join(row_html(r) for r in records)
    n = len(records)
    stats = stats_html(summary_tiles(records))
    downloads = "".join(
        f'<li><a href="{DOWNLOAD_DIR_NAME}/{t}.csv" download>{t}.csv</a></li>' for t in TABLES)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NaNDA Dataset Inventory</title>
<meta name="description" content="Every published National Neighborhood Data Archive (NaNDA) dataset, with authors, years, geographies, coverage, and citations.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&display=swap">
<style>
{STYLE}</style>
</head>
<body>
<a class="skip-link" href="#main">Skip to main content</a>
<div class="page">
<header>
  <div class="header-logo">
    <a href="{NANDA_HOMEPAGE}"><img src="assets/nanda-logo.svg" alt="NaNDA: National Neighborhood Data Archive" class="logo" width="812" height="140"></a>
  </div>
  <div>
    <h1>NaNDA Dataset Inventory</h1>
    <p class="tagline">Every published National Neighborhood Data Archive dataset, with its authors, years, geographies, coverage, and a ready-made citation.</p>
    {nav_html("inventory.html")}
  </div>
</header>

<main id="main">
{stats}
<section aria-labelledby="datasets-heading">
  <h2 id="datasets-heading">{n} published datasets</h2>
  <div class="filter-row">
    <label for="inv-search">Search</label>
    <input type="search" id="inv-search" placeholder="Title, author, state, geography, year, or DOI" aria-describedby="inv-count">
    <p class="filter-count" id="inv-count" aria-live="polite">Showing all {n} datasets</p>
  </div>
  <div class="table-scroll">
    <table>
      <caption class="visually-hidden">Published NaNDA datasets, sorted by title</caption>
      <colgroup><col class="col-title"><col><col><col><col><col></colgroup>
      <thead>
        <tr>
          <th scope="col">Dataset</th>
          <th scope="col">Authors</th>
          <th scope="col">Years</th>
          <th scope="col">Geographies</th>
          <th scope="col">Coverage</th>
          <th scope="col">Version</th>
        </tr>
      </thead>
      <tbody>
{rows}
      </tbody>
    </table>
  </div>
</section>

<section aria-labelledby="download-heading">
  <h2 id="download-heading">Download the inventory</h2>
  <p>Four CSV files, joined on <code>study_id</code>, with one value per cell:</p>
  <ul>{downloads}</ul>
  <p class="muted small">ICPSR datasets are curated by ICPSR. openICPSR datasets are self-published by NaNDA through ICPSR's self-deposit system.</p>
</section>
</main>

<footer>
  <ul>
    <li><a href="{NANDA_HOMEPAGE}">NaNDA homepage</a></li>
    <li><a href="{GITHUB_REPO}">Inventory page source code on GitHub</a></li>
  </ul>
  <p>Updated <time datetime="{built}">{built}</time>.</p>
</footer>
</div>

<script>
(function () {{
  const search = document.getElementById("inv-search");
  const count = document.getElementById("inv-count");
  const rows = Array.from(document.querySelectorAll("tbody tr"));
  const total = rows.length;
  function apply() {{
    const q = search.value.trim().toLowerCase();
    // A four-digit year also finds datasets whose years cover it (2015 finds 2010-2020).
    const year = /^\\d{{4}}$/.test(q) ? Number(q) : null;
    let shown = 0;
    rows.forEach(function (r) {{
      const covers = year !== null && r.dataset.start &&
        Number(r.dataset.start) <= year && year <= Number(r.dataset.end);
      const ok = !q || covers || r.dataset.search.includes(q);
      r.classList.toggle("row-hidden", !ok);
      if (ok) shown++;
    }});
    count.textContent = shown === total ? "Showing all " + total + " datasets"
                                        : "Showing " + shown + " of " + total + " datasets";
  }}
  search.addEventListener("input", apply);
  document.querySelectorAll(".copy-btn").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      const text = document.getElementById(btn.dataset.target).textContent;
      const status = btn.nextElementSibling;
      if (!navigator.clipboard) {{ status.textContent = "Select the text above to copy it."; return; }}
      navigator.clipboard.writeText(text).then(
        function () {{ status.textContent = "Copied"; }},
        function () {{ status.textContent = "Select the text above to copy it."; }});
    }});
  }});
}})();
</script>
</body>
</html>
"""


def build(input_dir: Path = INPUT_DIR, output_dir: Path = OUTPUT_DIR, built: str | None = None) -> int:
    records = load(input_dir)
    if not records:
        raise SystemExit("public_inventory/datasets.csv has no rows; refusing to write an empty page.")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "inventory.html").write_text(
        page_html(records, built or date.today().isoformat()), encoding="utf-8")
    dl = output_dir / DOWNLOAD_DIR_NAME
    dl.mkdir(exist_ok=True)
    for t in TABLES:
        shutil.copyfile(input_dir / f"{t}.csv", dl / f"{t}.csv")
    return len(records)


def main() -> None:
    import build_variables_page
    n = build()
    print(f"Wrote {OUTPUT_DIR / 'inventory.html'} with {n} datasets")
    nv = build_variables_page.build()
    print("No public_inventory/variables.csv; variables page skipped." if nv is None
          else f"Wrote {OUTPUT_DIR / 'variables.html'} with {nv} variables")


if __name__ == "__main__":
    main()
