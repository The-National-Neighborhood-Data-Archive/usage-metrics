"""
Build the public NaNDA variable search page, docs/variables.html, from public_inventory/.

Reads four of the tidy CSVs that nanda-inventory's export_public_inventory.py writes:
  datasets.csv        for each dataset's title and link
  variables.csv       one row per variable per dataset: label, type, role, notes
  variable_files.csv  which data file each variable is in, with its geography and vintage
  variable_topics.csv the topics each variable covers (optional; tagged automatically by
                      nanda-inventory's tag_topics.py from keyword rules)

The page answers "which datasets have X at geography Y": one row per variable per dataset,
with a search box (variable name, label, notes, topics, or dataset title), a topic filter, a
geography filter, and a switch for ID and time variables, which are hidden by default. The
table is plain HTML, so it reads without JavaScript; the filters add to it. Copies of
variables.csv, variable_files.csv, and variable_topics.csv go to docs/inventory-data/ for
download. Without variable_topics.csv the page still builds, with no Topic filter.

Run by build_inventory_page.py, so the same workflow step rebuilds both pages. A
public_inventory/ without variables.csv (an export from before the variable tables) skips
this page.
"""

from __future__ import annotations

import html
import shutil
from datetime import date
from pathlib import Path

from page_parts import GEO_ORDER, STATS_CSS, geo_levels_text, nav_html, stats_html

from build_inventory_page import (DOWNLOAD_DIR_NAME, GITHUB_REPO, INPUT_DIR, NANDA_HOMEPAGE,
                                  NANDA_PREFIX, OUTPUT_DIR, STYLE, read_csv)

TABLES = ("variables", "variable_files")
OPTIONAL_TABLES = ("variable_topics",)
HIDDEN_ROLES = ("geography id", "time")

# Why a published dataset has no variables here, by study_id. Any other dataset without
# variables is listed as not having its dictionary on file yet. (The alternate deposits of
# Land Cover and Hospitals, 220701 and 222901, left the public list on 2026-12-09, so they
# no longer need a reason here.)
NO_VARIABLES_REASON = {
    "120088": "Code only, with no data file.",
    "141121": "Made by colleagues outside NaNDA and cross-listed here. It has no data dictionary.",
}
NOT_ON_FILE = "Its data dictionary isn't on file yet."

EXTRA_STYLE = """
td code { font-size: 0.9rem; overflow-wrap: anywhere; }
.var-notes { margin-top: 0.3rem; }
.var-notes summary { cursor: pointer; font-size: 0.85rem; color: var(--nanda-blue-dark); }
.var-notes p { margin: 0.35rem 0 0; font-size: 0.85rem; }
.filter-row .check { font-weight: 400; display: inline-flex; align-items: center; gap: 0.4rem; }
.filter-row input[type="checkbox"] { width: 1.1rem; height: 1.1rem; }
table.vars { min-width: 960px; }
col.col-label { width: 30%; }
col.col-dataset { width: 24%; }
col.col-topics { width: 14%; }
"""


def geo_sort_key(label: tuple[str, str]) -> tuple[int, str, str]:
    geo, vintage = label
    return (GEO_ORDER.index(geo) if geo in GEO_ORDER else len(GEO_ORDER), geo, vintage)


def load(input_dir: Path) -> tuple[list[dict], int]:
    """One record per variable per dataset, sorted by dataset title then variable, and the
    number of datasets that have variables."""
    titles = {}
    for d in read_csv(input_dir / "datasets.csv"):
        titles[d["study_id"]] = (d["title"].removeprefix(NANDA_PREFIX),
                                 d.get("doi_url") or d.get("landing_url") or "")
    geos: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for f in read_csv(input_dir / "variable_files.csv"):
        if f.get("geography"):
            geos.setdefault((f["study_id"], f["variable"]), set()).add(
                (f["geography"], f.get("vintage", "")))
    topics: dict[tuple[str, str], list[str]] = {}
    topics_csv = input_dir / "variable_topics.csv"
    if topics_csv.exists():
        for t in read_csv(topics_csv):
            topics.setdefault((t["study_id"], t["variable"]), []).append(t["topic"])
    records = []
    for v in read_csv(input_dir / "variables.csv"):
        sid = v["study_id"]
        if sid not in titles:
            continue
        title, link = titles[sid]
        records.append({**v, "title": title, "link": link,
                        "topics": sorted(set(topics.get((sid, v["variable"]), [])),
                                         key=str.casefold),
                        "geographies": sorted(geos.get((sid, v["variable"]), set()),
                                              key=geo_sort_key)})
    records.sort(key=lambda r: (r["title"].casefold(), r["variable"].casefold()))
    return records, len({r["study_id"] for r in records})


def notes_html(notes: str) -> str:
    """Dictionary notes keep value codes on separate lines as a literal backslash-n."""
    lines = [html.escape(x.strip()) for x in notes.replace("\\n", "\n").splitlines() if x.strip()]
    return "<br>".join(lines)


def row_html(r: dict) -> str:
    e = html.escape
    title = e(r["title"])
    dataset = f'<a href="{e(r["link"])}">{title}</a>' if r["link"] else title
    geo_labels = [" ".join(p for p in g if p) for g in r["geographies"]]
    geos = "".join(f"<li>{e(g)}</li>" for g in geo_labels)
    geos_html = f'<ul class="plain">{geos}</ul>' if geos else '<span class="muted">Not listed</span>'
    label = e(r.get("label", "")) or '<span class="muted">No label</span>'
    notes = notes_html(r.get("notes", ""))
    notes_block = (f'<details class="var-notes"><summary>Notes<span class="visually-hidden"> on '
                   f'{e(r["variable"])}</span></summary><p>{notes}</p></details>') if notes else ""
    topics = r.get("topics", [])
    topics_html = e(", ".join(topics)) if topics else '<span class="muted">None</span>'
    search_text = " ".join([r["variable"], r.get("label", ""), r.get("notes", ""), r["title"],
                            r["study_id"], *topics]).casefold()
    return f"""<tr data-role="{e(r.get("role", ""))}" data-geo="{e("|".join(g[0] for g in r["geographies"]))}" data-topics="{e("|".join(topics))}" data-search="{e(search_text)}">
  <td><code>{e(r["variable"])}</code></td>
  <td>{label}{notes_block}</td>
  <td>{dataset}<br><span class="muted small">Study {e(r["study_id"])}</span></td>
  <td>{geos_html}</td>
  <td>{topics_html}</td>
  <td>{e(r.get("type", ""))}</td>
</tr>"""


def without_variables(input_dir: Path, records: list[dict]) -> list[tuple[str, str, str]]:
    """(study_id, title, reason) for each published dataset with no variables, by title."""
    have = {r["study_id"] for r in records}
    out = [(d["study_id"], d["title"].removeprefix(NANDA_PREFIX),
            NO_VARIABLES_REASON.get(d["study_id"], NOT_ON_FILE))
           for d in read_csv(input_dir / "datasets.csv") if d["study_id"] not in have]
    return sorted(out, key=lambda x: x[1].casefold())


def page_html(records: list[dict], n_datasets: int, built: str, n_published: int | None = None,
              missing: list[tuple[str, str, str]] | None = None,
              tables: tuple[str, ...] = TABLES) -> str:
    e = html.escape
    rows = "\n".join(row_html(r) for r in records)
    n = len(records)
    n_measures = sum(1 for r in records if r.get("role") not in HIDDEN_ROLES)
    geo_names = sorted({g[0] for r in records for g in r["geographies"]},
                       key=lambda g: geo_sort_key((g, "")))
    options = "".join(f'<option value="{e(g)}">{e(g)}</option>' for g in geo_names)
    topic_names = sorted({t for r in records for t in r.get("topics", [])}, key=str.casefold)
    topic_options = "".join(f'<option value="{e(t)}">{e(t)}</option>' for t in topic_names)
    topic_filter = (f'\n    <label for="var-topic">Topic</label>\n    <select id="var-topic">'
                    f'<option value="">All</option>{topic_options}</select>') if topic_names else ""
    topic_note = (" Topics are assigned automatically from each variable's dataset and "
                  "description, so a few may be loose. ID and time variables have no topic."
                  ) if topic_names else ""
    missing_html = ""
    if missing:
        items = "".join(f"<li><strong>{e(t)}</strong> (study {e(sid)}). {e(why)}</li>"
                        for sid, t, why in missing)
        missing_html = ("\n  <p>These published datasets have no variables listed:</p>"
                        f'\n  <ul>{items}</ul>')
    stats = stats_html([
        ("Variables", f"{n:,}", ""),
        ("Datasets with variables", f"{n_datasets:,}",
         f"of {n_published:,} published" if n_published else ""),
        ("Geography levels", str(len(geo_names)), geo_levels_text(set(geo_names))),
        ("Measures", f"{n_measures:,}", f"plus {n - n_measures:,} ID and time variables"),
    ])
    downloads = "".join(
        f'<li><a href="{DOWNLOAD_DIR_NAME}/{t}.csv" download>{t}.csv</a></li>' for t in tables)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NaNDA Variable Search</title>
<meta name="description" content="Search the variables in published National Neighborhood Data Archive (NaNDA) datasets by name, description, and geography.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&display=swap">
<style>
{STYLE}{STATS_CSS}{EXTRA_STYLE}</style>
</head>
<body>
<a class="skip-link" href="#main">Skip to main content</a>
<div class="page">
<header>
  <div class="header-logo">
    <a href="{NANDA_HOMEPAGE}"><img src="assets/nanda-logo.svg" alt="NaNDA: National Neighborhood Data Archive" class="logo" width="812" height="140"></a>
  </div>
  <div>
    <h1>NaNDA Variable Search</h1>
    <p class="tagline">Find which NaNDA datasets measure what you need, and at which geography.</p>
    {nav_html("variables.html")}
  </div>
</header>

<main id="main">
{stats}
<section aria-labelledby="vars-heading">
  <h2 id="vars-heading">Variables in {n_datasets} datasets</h2>
  <div class="filter-row">
    <label for="var-search">Search</label>
    <input type="search" id="var-search" placeholder="For example: poverty, broadband, parks" aria-describedby="var-count">{topic_filter}
    <label for="var-geo">Geography</label>
    <select id="var-geo"><option value="">All</option>{options}</select>
    <label class="check"><input type="checkbox" id="var-ids"> Show ID and time variables</label>
  </div>
  <p class="filter-count" id="var-count" aria-live="polite">Showing all {n} variables</p>
  <div class="table-scroll">
    <table class="vars">
      <caption class="visually-hidden">Variables in published NaNDA datasets, sorted by dataset title</caption>
      <colgroup><col><col class="col-label"><col class="col-dataset"><col><col class="col-topics"><col></colgroup>
      <thead>
        <tr>
          <th scope="col">Variable</th>
          <th scope="col">Description</th>
          <th scope="col">Dataset</th>
          <th scope="col">Geographies</th>
          <th scope="col">Topics</th>
          <th scope="col">Type</th>
        </tr>
      </thead>
      <tbody>
{rows}
      </tbody>
    </table>
  </div>
</section>

<section aria-labelledby="about-heading">
  <h2 id="about-heading">About this list</h2>
  <p>Each row is one variable in one dataset, taken from that dataset's data dictionary. Geographies list every data file the variable appears in, with its boundary year where the file states one.{topic_note} See the <a href="inventory.html">dataset inventory</a> for every published dataset.</p>{missing_html}
  <p>Download the variable tables. They join to the inventory files on <code>study_id</code>:</p>
  <ul>{downloads}</ul>
</section>
</main>

<footer>
  <ul>
    <li><a href="{NANDA_HOMEPAGE}">NaNDA homepage</a></li>
    <li><a href="{GITHUB_REPO}">Variable search source code on GitHub</a></li>
  </ul>
  <p>Updated <time datetime="{built}">{built}</time>.</p>
</footer>
</div>

<script>
(function () {{
  const search = document.getElementById("var-search");
  const geo = document.getElementById("var-geo");
  const topic = document.getElementById("var-topic");
  const ids = document.getElementById("var-ids");
  const count = document.getElementById("var-count");
  const rows = Array.from(document.querySelectorAll("tbody tr"));
  const hidden = {list(HIDDEN_ROLES)!r};
  function apply() {{
    const q = search.value.trim().toLowerCase();
    const g = geo.value;
    const t = topic ? topic.value : "";
    let shown = 0;
    rows.forEach(function (r) {{
      const ok = (!q || r.dataset.search.includes(q)) &&
                 (!g || r.dataset.geo.split("|").includes(g)) &&
                 (!t || r.dataset.topics.split("|").includes(t)) &&
                 (ids.checked || !hidden.includes(r.dataset.role));
      r.classList.toggle("row-hidden", !ok);
      if (ok) shown++;
    }});
    count.textContent = "Showing " + shown + " variable" + (shown === 1 ? "" : "s") +
      (ids.checked ? "" : " (ID and time variables hidden)");
  }}
  search.addEventListener("input", apply);
  geo.addEventListener("change", apply);
  if (topic) topic.addEventListener("change", apply);
  ids.addEventListener("change", apply);
  apply();
}})();
</script>
</body>
</html>
"""


def build(input_dir: Path = INPUT_DIR, output_dir: Path = OUTPUT_DIR,
          built: str | None = None) -> int | None:
    """Write docs/variables.html and the download copies. None when there is no
    variables.csv to build from."""
    if not (input_dir / "variables.csv").exists():
        return None
    records, n_datasets = load(input_dir)
    tables = TABLES + tuple(t for t in OPTIONAL_TABLES if (input_dir / f"{t}.csv").exists())
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "variables.html").write_text(
        page_html(records, n_datasets, built or date.today().isoformat(),
                  len(read_csv(input_dir / "datasets.csv")),
                  without_variables(input_dir, records), tables), encoding="utf-8")
    dl = output_dir / DOWNLOAD_DIR_NAME
    dl.mkdir(exist_ok=True)
    for t in tables:
        shutil.copyfile(input_dir / f"{t}.csv", dl / f"{t}.csv")
    return len(records)


if __name__ == "__main__":
    n = build()
    print("No public_inventory/variables.csv; variables page skipped." if n is None
          else f"Wrote {OUTPUT_DIR / 'variables.html'} with {n} variables")
