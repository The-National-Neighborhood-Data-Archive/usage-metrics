"""
Build the public NaNDA inventory page, docs/inventory.html, from public_inventory/.

public_inventory/ holds tidy CSVs joined on study_id (datasets, authors, geographies, coverage,
topics). They are written by nanda-inventory's export_public_inventory.py from its database/
tables and pushed here by its publish run. This script never edits them.

Outputs (all under docs/ so GitHub Pages serves them):
  docs/inventory.html                     the page: one row per published dataset, with its
                                          one-line description, topics, and all-time download
                                          total, a row of topic filter buttons, a search box
                                          (title, description, topic, author, place or state,
                                          geography, year, or DOI), Geography and Year
                                          dropdowns with a Clear filters button, and a citation
                                          for each dataset. The table is plain HTML, so it reads
                                          without JavaScript; the topic buttons, the dropdowns
                                          (hidden until the script runs), the search and the
                                          copy buttons add to it.
  docs/inventory-data/{datasets,authors,geographies,coverage,topics}.csv
                                          copies of the five CSVs, for download
  docs/inventory-data/nanda-dataset-inventory.xlsx
                                          the same five tables as one workbook, for forwarding

The Downloads column comes from build_dashboard.load_current(), so it shows the same figure
as the usage dashboard's table for each study and links to that row. Without a snapshot in
data/ the column reads "Not available" and the build still succeeds.

main() also runs build_variables_page.py, which writes docs/variables.html (the variable
search) and copies variables.csv and variable_files.csv to docs/inventory-data/.

Rebuilt by .github/workflows/build-dashboard.yml whenever public_inventory/ changes on main.
"""

from __future__ import annotations

import csv
import html
import json
import shutil
from datetime import date
from pathlib import Path

from page_parts import (GEO_ORDER, NAV_CSS, STATS_LINE_CSS, geo_levels_text, nav_html,
                        stats_line_html)

INPUT_DIR = Path("public_inventory")
OUTPUT_DIR = Path("docs")
DOWNLOAD_DIR_NAME = "inventory-data"
WORKBOOK_NAME = "nanda-dataset-inventory.xlsx"
TABLES = ("datasets", "authors", "geographies", "coverage", "topics")
# Header of each tidy CSV, used when an older export lacks the file (topics arrived 2026-12).
TABLE_HEADERS = {
    "datasets": ["study_id", "title", "description", "publication_route", "archive", "version",
                 "version_date", "doi", "doi_url", "landing_url", "years_start", "years_end", "citation"],
    "authors": ["study_id", "author_order", "author"],
    "geographies": ["study_id", "geography", "vintage", "unique_id"],
    "coverage": ["study_id", "area"],
    "topics": ["study_id", "topic"],
}
DATA_DIR = Path("data")
INVENTORY_CSV = Path("inventory.csv")
# The 20 approved NaNDA topics (nanda-inventory data/topics.csv, approved 2026-12-01). Used only
# to report which approved topics got no filter button; the buttons themselves come from
# topics.csv, so a topic no listed dataset carries never shows a dead control.
APPROVED_TOPICS = [
    "Arts and Entertainment", "COVID-19", "Community and Civic Life", "Crime and Public Safety",
    "Education and Job Training", "Food Access", "Health Care", "Housing and Mortgages",
    "Income and Poverty", "Internet and Broadband", "Jobs and Workers", "Land Cover and Urbanicity",
    "Parks and Recreation", "Pollution", "Population and Demographics", "Social Services",
    "Stores and Services", "Transportation and Walkability", "Voting and Elections",
    "Weather and Climate",
]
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
    topics_path = input_dir / "topics.csv"
    topics = read_csv(topics_path) if topics_path.exists() else []

    authors_by_id: dict[str, list[tuple[int, str]]] = {}
    for a in authors:
        authors_by_id.setdefault(a["study_id"], []).append((int(a["author_order"]), a["author"]))
    geos_by_id: dict[str, list[dict]] = {}
    for g in geos:
        geos_by_id.setdefault(g["study_id"], []).append(g)
    areas_by_id: dict[str, list[str]] = {}
    for c in coverage:
        areas_by_id.setdefault(c["study_id"], []).append(c["area"])
    topics_by_id: dict[str, list[str]] = {}
    for t in topics:
        if t["topic"] and t["topic"] not in topics_by_id.setdefault(t["study_id"], []):
            topics_by_id[t["study_id"]].append(t["topic"])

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
            # In file order: nanda-inventory lists a dataset's main topic first.
            "topics": topics_by_id.get(sid, []),
            "description": (d.get("description") or "").strip(),
        })
    return sorted(records, key=lambda r: sort_key(r["title"]))


def topics_in_use(records: list[dict]) -> list[str]:
    """The topics tagged on at least one listed dataset, alphabetical ignoring case (so
    Community and Civic Life comes before COVID-19, as on the NaNDA website): the buttons."""
    return sorted({t for r in records for t in r.get("topics", [])}, key=str.casefold)


def load_downloads(data_dir: Path = DATA_DIR, inventory_csv: Path = INVENTORY_CSV) -> dict[str, int] | None:
    """study_id -> all-time download total, the same figure the usage dashboard shows, from
    build_dashboard.load_current(). None when data_dir has no latest snapshot."""
    import build_dashboard
    current = build_dashboard.load_current(data_dir, inventory_csv)
    if current is None:
        return None
    totals = current["total_downloads"].fillna(0).astype(int)
    return {str(int(sid)): int(n) for sid, n in zip(current["study_id"], totals)}


STYLE = """:root {
  --nanda-blue-dark: #004a98;
  --nanda-blue-light: #1d9add;
  --bg: #ffffff;
  --surface: #ffffff;
  --text: #1a2c5b;
  --muted: #555555;
  --border: #d0d7de;
  --row-hover: #eaf4fb;
  --focus: #004a98;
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
.header-logo .logo { height: 140px; width: auto; max-width: 100%; display: block; }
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
.more-filters:not([hidden]) { display: flex; align-items: center; flex-wrap: wrap; gap: 0.75rem 1rem; }
.clear-btn { font: inherit; font-size: 0.9rem; padding: 0.4rem 0.8rem; border: 2px solid var(--nanda-blue-dark);
  border-radius: 4px; background: #fff; color: var(--nanda-blue-dark); cursor: pointer; }
.clear-btn:hover { background: var(--row-hover); }
.topic-filter { display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0 0 1rem; }
.topic-filter .topic-label { font-weight: 700; align-self: center; margin-right: 0.25rem; }
.topic-btn { font: inherit; font-size: 0.9rem; padding: 0.35rem 0.8rem; border: 2px solid var(--nanda-blue-dark);
  border-radius: 999px; background: #fff; color: var(--nanda-blue-dark); cursor: pointer; line-height: 1.2; }
.topic-btn:hover { background: var(--row-hover); }
.topic-btn[aria-pressed="true"] { background: var(--nanda-blue-dark); color: #fff; }
.description { margin: 0.3rem 0 0; font-weight: 400; }
td.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
th.num { text-align: right; }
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
  .header-logo .logo { height: 80px; }
  section { padding: 1.1rem; }
  th, td { padding: 0.5rem 0.55rem; }
}
.sort-btn { appearance: none; background: transparent; border: 0; padding: 0; margin: 0; font: inherit;
  font-weight: 700; color: inherit; cursor: pointer; text-align: inherit; display: inline-flex;
  align-items: center; gap: 0.35rem; }
th.num .sort-btn { justify-content: flex-end; width: 100%; }
.sort-btn:hover { text-decoration: underline; text-underline-offset: 3px; }
th[aria-sort="ascending"] .sort-btn::after { content: "\\25B2"; font-size: 0.75em; color: var(--nanda-blue-dark); }
th[aria-sort="descending"] .sort-btn::after { content: "\\25BC"; font-size: 0.75em; color: var(--nanda-blue-dark); }
th[aria-sort="none"] .sort-btn::after { content: "\\2195"; font-size: 0.8em; color: var(--muted); }
""" + NAV_CSS + STATS_LINE_CSS


def downloads_cell(sid: str, title: str, downloads: dict[str, int] | None) -> str:
    """The all-time total from the dashboard, linked to the study's row there. "Not available"
    when there is no snapshot, or when the snapshot has no row for the study yet (a dataset
    published after the last scrape). The link's name carries the dataset title for screen
    readers, so a list of links is not forty bare numbers."""
    if downloads is None or sid not in downloads:
        return '<td class="num" data-sort=""><span class="muted">Not available</span></td>'
    return (f'<td class="num" data-sort="{downloads[sid]}"><a href="index.html#study-{html.escape(sid)}">{downloads[sid]:,}'
            f'<span class="visually-hidden"> downloads, see the usage dashboard row for '
            f'{html.escape(title.removeprefix(NANDA_PREFIX))}</span></a></td>')


QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def plain_quotes(text: str) -> str:
    """Curly quotes (which website descriptions keep) folded to straight ones, so a typed
    "veteran's" finds "veteran\u2019s". The page script does the same to the query."""
    return text.translate(QUOTES)


def row_html(r: dict, downloads: dict[str, int] | None = None, has_variables: bool = False) -> str:
    e = html.escape
    sid = e(r["study_id"])
    link = r.get("doi_url") or r.get("landing_url") or ""
    title = e(r["title"])
    title_html = f'<a href="{e(link)}">{title}</a>' if link else title
    description = r.get("description", "")
    desc_html = f'\n    <p class="description">{e(description)}</p>' if description else ""
    topics = r.get("topics", [])
    topics_html = e(", ".join(topics)) or '<span class="muted">None</span>'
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
    vars_html = (f'\n    <p class="small"><a href="variables.html?dataset={sid}">Browse its variables'
                 f'<span class="visually-hidden"> in {title}</span></a></p>') if has_variables else ""
    start, end = r.get("years_start", ""), r.get("years_end", "")
    # Coverage is searchable by each area name ("Alaska", "Puerto Rico", "territories"), by
    # the shown text ("50 states"), and by each state or territory in an area ("Colorado").
    places = " ".join(p for a in cov for p in AREA_PLACES.get(a, []))
    search_text = " ".join([r["title"], description, " ".join(topics), " ".join(r["authors"]),
                            " ".join(r["geographies"]), " ".join(cov), coverage_text(cov), places,
                            years_text(start, end), doi, r["study_id"]]).casefold()
    search_text = plain_quotes(search_text)
    span = (f' data-start="{e(start or end)}" data-end="{e(end or start)}"'
            if (start or end).isdigit() and (end or start).isdigit() else "")
    geo_levels = "|".join(sorted(r.get("geo_levels", set())))
    return f"""<tr data-search="{e(search_text)}" data-topics="{e("|".join(topics))}" data-geo="{e(geo_levels)}"{span}>
  <td class="title-cell" data-sort="{e(r["title"].removeprefix(NANDA_PREFIX).casefold())}">{title_html}{desc_html}{doi_html}{vars_html}
    <details class="cite">
      <summary>How to cite<span class="visually-hidden"> {title}</span></summary>
      <p id="cite-{sid}" class="citation">{e(r.get("citation", ""))}</p>
      <button type="button" class="copy-btn" data-target="cite-{sid}">Copy citation</button>
      <span class="copy-status" role="status" aria-live="polite"></span>
    </details>
  </td>
  <td>{authors}</td>
  <td data-sort="{e(start or end)}">{years}</td>
  <td>{geos_html}</td>
  <td>{cov_html}</td>
  <td>{topics_html}</td>
  {downloads_cell(r["study_id"], r["title"], downloads)}
  <td data-sort="{e(vdate.replace("-", ""))}">{version}{vdate_html}</td>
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


def geo_levels_in_use(records: list[dict]) -> list[str]:
    """Geography levels on at least one listed dataset, in the usual NaNDA order."""
    names = {g for r in records for g in r.get("geo_levels", set())}
    return sorted(names, key=lambda g: (GEO_ORDER.index(g) if g in GEO_ORDER else len(GEO_ORDER), g))


def years_in_use(records: list[dict]) -> list[int]:
    """Every year from the earliest start to the latest end, newest first."""
    years = [int(y) for r in records for y in (r.get("years_start", ""), r.get("years_end", ""))
             if str(y).isdigit()]
    return list(range(max(years), min(years) - 1, -1)) if years else []


def page_html(records: list[dict], built: str, downloads: dict[str, int] | None = None,
              with_variables: set[str] | None = None) -> str:
    e = html.escape
    with_variables = with_variables or set()
    rows = "\n".join(row_html(r, downloads, r["study_id"] in with_variables) for r in records)
    n = len(records)
    # The tiles' figures as one line, so the search box is near the top of the page.
    stats = stats_line_html([(value, label[0].lower() + label[1:], "")
                             for label, value, _ in summary_tiles(records)])
    files = (f'<li><a href="{DOWNLOAD_DIR_NAME}/{WORKBOOK_NAME}" download>{WORKBOOK_NAME}</a>'
             ' (one Excel workbook, for forwarding)</li>')
    csv_files = "".join(
        f'<li><a href="{DOWNLOAD_DIR_NAME}/{t}.csv" download>{t}.csv</a></li>' for t in TABLES)
    topics_json = json.dumps(topics_in_use(records)).replace("</", "<\\/")
    geo_options = "".join(f'<option value="{e(g)}">{e(g)}</option>' for g in geo_levels_in_use(records))
    year_options = "".join(f'<option value="{y}">{y}</option>' for y in years_in_use(records))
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
    <input type="search" id="inv-search" placeholder="Title, topic, author, state, geography, year, or DOI" aria-describedby="inv-count">
    <div class="more-filters" id="more-filters" hidden>
      <label for="inv-geo">Geography</label>
      <select id="inv-geo"><option value="">All</option>{geo_options}</select>
      <label for="inv-year">Year</label>
      <select id="inv-year"><option value="">All</option>{year_options}</select>
      <button type="button" class="clear-btn" id="inv-clear">Clear filters</button>
    </div>
    <p class="filter-count" id="inv-count" aria-live="polite">Showing all {n} datasets</p>
  </div>
  <div class="topic-filter" id="topic-filter" role="group" aria-label="Filter by topic"></div>
  <div class="table-scroll">
    <table>
      <caption class="visually-hidden">Published NaNDA datasets, sorted by title. Column headers with buttons sort the table.</caption>
      <colgroup><col class="col-title"><col><col><col><col><col><col><col></colgroup>
      <thead>
        <tr>
          <th scope="col" aria-sort="ascending"><button type="button" class="sort-btn" data-type="text">Dataset</button></th>
          <th scope="col">Authors</th>
          <th scope="col" aria-sort="none"><button type="button" class="sort-btn" data-type="num">Years</button></th>
          <th scope="col">Geographies</th>
          <th scope="col">Coverage</th>
          <th scope="col">Topics</th>
          <th scope="col" class="num" aria-sort="none"><button type="button" class="sort-btn" data-type="num">Downloads</button></th>
          <th scope="col" aria-sort="none"><button type="button" class="sort-btn" data-type="num">Version</button></th>
        </tr>
      </thead>
      <tbody>
{rows}
      </tbody>
    </table>
  </div>
  <p class="muted small">Downloads are all-time totals as counted by the usage dashboard; see its <a href="index.html#methodology-heading">How this is calculated</a> section.</p>
</section>

<section aria-labelledby="download-heading">
  <h2 id="download-heading">Download the inventory</h2>
  <ul>{files}</ul>
  <p>Five CSV files, joined on <code>study_id</code>, with one value per cell:</p>
  <ul>{csv_files}</ul>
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
  // Topics tagged on at least one listed dataset, alphabetical. All comes first; the
  // buttons are made here so a page without JavaScript shows no dead controls.
  const topics = {topics_json};
  const group = document.getElementById("topic-filter");
  let topic = "";
  const buttons = [];
  function makeButton(label, value) {{
    const b = document.createElement("button");
    b.type = "button";
    b.className = "topic-btn";
    b.textContent = label;
    b.dataset.topic = value;
    b.setAttribute("aria-pressed", value === topic ? "true" : "false");
    b.addEventListener("click", function () {{
      setTopic(value);   // pressing the pressed topic again leaves it pressed; All is the way back
      apply();
    }});
    group.appendChild(b);
    buttons.push(b);
  }}
  const label = document.createElement("span");
  label.className = "topic-label";
  label.textContent = "Topic";
  label.setAttribute("aria-hidden", "true");   // the group's name already says it
  group.appendChild(label);
  makeButton("All", "");
  topics.forEach(function (t) {{ makeButton(t, t); }});
  // Geography and Year dropdowns, shown only when this script runs.
  const geo = document.getElementById("inv-geo");
  const yearSel = document.getElementById("inv-year");
  document.getElementById("more-filters").hidden = false;
  function setTopic(value) {{
    topic = value;
    buttons.forEach(function (x) {{ x.setAttribute("aria-pressed", x.dataset.topic === topic ? "true" : "false"); }});
  }}
  function apply() {{
    const q = search.value.trim().toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"');
    // A four-digit year also finds datasets whose years cover it (2015 finds 2010-2020).
    const year = /^\\d{{4}}$/.test(q) ? Number(q) : null;
    let shown = 0;
    rows.forEach(function (r) {{
      const covers = year !== null && r.dataset.start &&
        Number(r.dataset.start) <= year && year <= Number(r.dataset.end);
      const inTopic = !topic || r.dataset.topics.split("|").includes(topic);
      const inGeo = !geo.value || r.dataset.geo.split("|").includes(geo.value);
      const y = yearSel.value ? Number(yearSel.value) : null;
      const inYear = y === null || (r.dataset.start &&
        Number(r.dataset.start) <= y && y <= Number(r.dataset.end));
      const ok = inTopic && inGeo && inYear && (!q || covers || r.dataset.search.includes(q));
      r.classList.toggle("row-hidden", !ok);
      if (ok) shown++;
    }});
    count.textContent = shown === total ? "Showing all " + total + " datasets"
                                        : "Showing " + shown + " of " + total + " datasets";
  }}
  search.addEventListener("input", apply);
  geo.addEventListener("change", apply);
  yearSel.addEventListener("change", apply);
  document.getElementById("inv-clear").addEventListener("click", function () {{
    search.value = "";
    geo.value = "";
    yearSel.value = "";
    setTopic("");
    apply();
    search.focus();
  }});
  // Sortable columns. Each sortable cell carries data-sort; a blank value (no download
  // count, no year) always goes last. Numbers sort high to low first, text A to Z.
  const tbody = document.querySelector("tbody");
  const ths = Array.from(document.querySelectorAll("thead th"));
  ths.forEach(function (th, i) {{
    const btn = th.querySelector(".sort-btn");
    if (!btn) return;
    btn.addEventListener("click", function () {{
      const num = btn.dataset.type === "num";
      const now = th.getAttribute("aria-sort");
      const asc = now === "none" ? !num : now === "descending";
      ths.forEach(function (x) {{ if (x.hasAttribute("aria-sort")) x.setAttribute("aria-sort", "none"); }});
      th.setAttribute("aria-sort", asc ? "ascending" : "descending");
      const sorted = rows.slice().sort(function (a, b) {{
        const av = a.cells[i].dataset.sort || "", bv = b.cells[i].dataset.sort || "";
        if (!av || !bv) return (!av) - (!bv);
        const c = num ? Number(av) - Number(bv) : av.localeCompare(bv);
        return asc ? c : -c;
      }});
      sorted.forEach(function (r) {{ tbody.appendChild(r); }});
    }});
  }});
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


WORKBOOK_COLUMNS = ["Study ID", "Title", "Description", "Topics", "Authors", "Years", "Geographies",
                    "Coverage", "Version", "Version date", "DOI", "DOI URL", "Landing URL",
                    "Downloads", "Citation"]
WORKBOOK_WIDTHS = {"Title": 60, "Description": 60, "Citation": 60, "Authors": 35, "Topics": 35,
                   "Geographies": 35, "Coverage": 35, "DOI URL": 35, "Landing URL": 35}


def cell_value(text: str):
    """A CSV string as a workbook cell: whole numbers (study IDs, author order, vintages) as
    int so Excel sorts them as numbers; a string that starts with "=" kept as text, not a
    formula."""
    if text.isdigit():
        return int(text)
    return "'" + text if text.startswith("=") else text


def write_workbook(records: list[dict], input_dir: Path, path: Path,
                   downloads: dict[str, int] | None, built: str) -> None:
    """One workbook: a Datasets sheet (one row per dataset, the page's text) and the tidy
    authors, geographies, coverage, and topics tables as their own sheets. Variables are
    left out; they have their own CSVs and the variable search. The file's created and
    modified times are the page's build date, so a rebuild with the same inputs gives the
    same bytes and nothing spurious is committed."""
    from datetime import datetime
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    stamp = datetime.fromisoformat(built)
    wb.properties.created = stamp
    wb.properties.modified = stamp
    ws = wb.active
    ws.title = "Datasets"
    ws.append(WORKBOOK_COLUMNS)
    for r in records:
        sid = r["study_id"]
        count = downloads.get(sid) if downloads else None
        ws.append([cell_value(c) for c in (
            sid, r["title"], r.get("description", ""), ", ".join(r.get("topics", [])),
            ", ".join(r["authors"]), years_text(r.get("years_start", ""), r.get("years_end", "")),
            ", ".join(r["geographies"]), coverage_text(r.get("areas", [])), r.get("version", ""),
            r.get("version_date", ""), r.get("doi", ""), r.get("doi_url", ""), r.get("landing_url", ""))]
            + [count if count is not None else "Not available", cell_value(r.get("citation", ""))])
    for sheet, name in (("Authors", "authors"), ("Geographies", "geographies"),
                        ("Coverage", "coverage"), ("Topics", "topics")):
        w = wb.create_sheet(sheet)
        path_csv = input_dir / f"{name}.csv"
        if not path_csv.exists():
            w.append(TABLE_HEADERS[name])
            continue
        with open(path_csv, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            w.append(next(reader))
            for row in reader:
                w.append([cell_value(c) for c in row])
    for w in wb.worksheets:
        w.freeze_panes = "A2"
        for cell in w[1]:
            cell.font = Font(bold=True)
        for i, cell in enumerate(w[1], start=1):
            w.column_dimensions[get_column_letter(i)].width = WORKBOOK_WIDTHS.get(cell.value, 14)
    wb.save(path)
    fix_zip_times(path, stamp)


def fix_zip_times(path: Path, stamp) -> None:
    """Rewrite the .xlsx (a zip file) with every entry dated `stamp`. openpyxl stamps each
    entry with the clock time of the save, so two builds a second or two apart gave
    different bytes: a spurious commit of the workbook, and a test that failed now and then.
    openpyxl also overwrites the document's modified time with the clock on save, so that is
    set back to `stamp` here too."""
    import re
    import zipfile
    with zipfile.ZipFile(path) as z:
        entries = [(i, z.read(i.filename)) for i in z.infolist()]
    when = stamp.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    entries = [(i, re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>" + when, d)
                if i.filename == "docProps/core.xml" else d) for i, d in entries]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for info, data in entries:
            fixed = zipfile.ZipInfo(info.filename, date_time=stamp.timetuple()[:6])
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = info.external_attr
            z.writestr(fixed, data)


def variable_study_ids(input_dir: Path) -> set[str]:
    """Study IDs with at least one variable in variables.csv, so their inventory rows link to
    the variable search. Empty when there is no variables.csv."""
    path = input_dir / "variables.csv"
    return {v["study_id"] for v in read_csv(path)} if path.exists() else set()


def build(input_dir: Path = INPUT_DIR, output_dir: Path = OUTPUT_DIR, built: str | None = None,
          downloads: dict[str, int] | None = None) -> int:
    records = load(input_dir)
    if not records:
        raise SystemExit("public_inventory/datasets.csv has no rows; refusing to write an empty page.")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "inventory.html").write_text(
        page_html(records, built or date.today().isoformat(), downloads,
              variable_study_ids(input_dir)), encoding="utf-8")
    dl = output_dir / DOWNLOAD_DIR_NAME
    dl.mkdir(exist_ok=True)
    for t in TABLES:
        src = input_dir / f"{t}.csv"
        if src.exists():
            shutil.copyfile(src, dl / f"{t}.csv")
        else:
            # An export from before the topics table: the copy is the header alone.
            (dl / f"{t}.csv").write_text(",".join(TABLE_HEADERS[t]) + "\n", encoding="utf-8")
    write_workbook(records, input_dir, dl / WORKBOOK_NAME, downloads, built or date.today().isoformat())
    used = topics_in_use(records)
    unused = [t for t in APPROVED_TOPICS if t not in used]
    if unused:
        print(f"  Topics with no button (no listed dataset carries them): {', '.join(unused)}")
    unknown = [t for t in used if t not in APPROVED_TOPICS]
    if unknown:
        print(f"  Topics in topics.csv that are not in the approved list: {', '.join(unknown)}")
    return len(records)


def main() -> None:
    import build_variables_page
    downloads = load_downloads()
    if downloads is None:
        print("No data/nanda_usage_stats_latest.csv; the Downloads column reads Not available.")
    n = build(downloads=downloads)
    print(f"Wrote {OUTPUT_DIR / 'inventory.html'} with {n} datasets")
    nv = build_variables_page.build()
    print("No public_inventory/variables.csv; variables page skipped." if nv is None
          else f"Wrote {OUTPUT_DIR / 'variables.html'} with {nv} variables")


if __name__ == "__main__":
    main()
