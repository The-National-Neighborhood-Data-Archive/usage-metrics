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
import re
import shutil
from datetime import date
from pathlib import Path

from page_parts import GEO_ORDER, nav_html, stats_line_html

from build_inventory_page import (DOWNLOAD_DIR_NAME, GITHUB_REPO, INPUT_DIR, NANDA_HOMEPAGE,
                                  NANDA_PREFIX, OUTPUT_DIR, STYLE, read_csv, years_in_use)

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
.filter-row .field { display: inline-flex; align-items: center; gap: 0.5rem; min-width: 0; max-width: 100%; }
.filter-row .field select { min-width: 0; max-width: 100%; }
#var-dataset { width: 20rem; }
.filter-row .check { font-weight: 400; display: inline-flex; align-items: center; gap: 0.4rem; }
.filter-row input[type="checkbox"] { width: 1.1rem; height: 1.1rem; }
table.vars { min-width: 760px; }
col.col-label { width: 38%; }
col.col-topics { width: 18%; }
tr.ds-head th { background: var(--row-hover); font-size: 1rem; padding-top: 0.85rem; }
tr.ds-head:hover { background: transparent; }
tr.ds-head .muted { font-weight: 400; }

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
                                 d.get("doi_url") or d.get("landing_url") or "",
                                 d.get("years_start", ""), d.get("years_end", ""))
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
        title, link, start, end = titles[sid]
        records.append({**v, "title": title, "link": link, "years_start": start, "years_end": end,
                        "topics": sorted(set(topics.get((sid, v["variable"]), [])),
                                         key=str.casefold),
                        "geographies": sorted(geos.get((sid, v["variable"]), set()),
                                              key=geo_sort_key)})
    records.sort(key=lambda r: (r["title"].casefold(), r["variable"].casefold()))
    return records, len({r["study_id"] for r in records})


# "<topic> by <geography>, United States, <years>" (or "of" / "in" the geography). The Dataset
# filter shows the topic alone, since Geography and Year are filters of their own.
TITLE_PARTS = re.compile(
    r"(?P<topic>.*?)\s+(?:by|of|in)\s+(?P<geo>(?:Census|ZIP|ZCTA|County|Counties|Transit|School|Block).*?),"
    r"\s*(?:United States,\s*)?(?P<years>[^,]*\d{4}.*)$")


def short_names(titles: dict[str, str]) -> dict[str, str]:
    """study_id -> the title without its geography and years, for the Dataset filter. Datasets
    that share a name (Essential Workers 2016-2020 and 2018-2022) share one option, since the
    Geography and Year filters tell them apart. A title that doesn't fit the usual pattern is
    kept whole."""
    out = {}
    for sid, t in titles.items():
        m = TITLE_PARTS.match(t)
        out[sid] = m["topic"] if m else t
    return out


def dataset_options(titles: dict[str, str]) -> list[tuple[str, str]]:
    """(value, name) for each Dataset filter option, by name. The value lists the option's
    study IDs, comma-separated."""
    by_name: dict[str, list[str]] = {}
    for sid, name in short_names(titles).items():
        by_name.setdefault(name, []).append(sid)
    return [(",".join(sorted(ids)), name) for name, ids in sorted(by_name.items(), key=lambda x: x[0].casefold())]


def notes_html(notes: str) -> str:
    """Dictionary notes keep value codes on separate lines as a literal backslash-n."""
    lines = [html.escape(x.strip()) for x in notes.replace("\\n", "\n").splitlines() if x.strip()]
    return "<br>".join(lines)


def row_html(r: dict) -> str:
    e = html.escape
    geo_labels = [" ".join(p for p in g if p) for g in r["geographies"]]
    geos = "".join(f"<li>{e(g)}</li>" for g in geo_labels)
    geos_html = f'<ul class="plain">{geos}</ul>' if geos else '<span class="muted">Not listed</span>'
    label = e(r.get("label", "")) or '<span class="muted">No label</span>'
    notes = notes_html(r.get("notes", ""))
    notes_block = (f'<details class="var-notes"><summary>Notes<span class="visually-hidden"> on '
                   f'{e(r["variable"])}</span></summary><p>{notes}</p></details>') if notes else ""
    topics = r.get("topics", [])
    topics_html = e(", ".join(topics)) if topics else '<span class="muted">None</span>'
    # The dataset title and study ID are searched on the dataset's group, not on each row.
    search_text = " ".join([r["variable"], r.get("label", ""), r.get("notes", ""),
                            *topics]).casefold()
    return f"""<tr data-role="{e(r.get("role", ""))}" data-geo="{e("|".join(g[0] for g in r["geographies"]))}" data-topics="{e("|".join(topics))}" data-search="{e(search_text)}">
  <td><code>{e(r["variable"])}</code></td>
  <td>{label}{notes_block}</td>
  <td>{geos_html}</td>
  <td>{topics_html}</td>
  <td>{e(r.get("type", ""))}</td>
</tr>"""


def groups_html(records: list[dict]) -> str:
    """One <tbody> per dataset, in the records' order (by title): a heading row with the
    dataset's title and study ID, then its variables. The title is written once per dataset
    rather than on every row, which keeps the page small; the page script searches it on the
    group."""
    e = html.escape
    out = []
    i = 0
    while i < len(records):
        sid = records[i]["study_id"]
        j = i
        while j < len(records) and records[j]["study_id"] == sid:
            j += 1
        r = records[i]
        title = e(r["title"])
        name = f'<a href="{e(r["link"])}">{title}</a>' if r["link"] else title
        search = e(f'{r["title"]} {sid}'.casefold())
        start, end = r.get("years_start", ""), r.get("years_end", "")
        span = (f' data-start="{e(start or end)}" data-end="{e(end or start)}"'
                if (start or end).isdigit() and (end or start).isdigit() else "")
        rows = "\n".join(row_html(x) for x in records[i:j])
        out.append(f"""<tbody class="ds-group" id="study-{e(sid)}" data-study="{e(sid)}" data-search="{search}"{span}>
<tr class="ds-head"><th scope="rowgroup" colspan="5">{name} <span class="muted small">Study {e(sid)}</span></th></tr>
{rows}
</tbody>""")
        i = j
    return "\n".join(out)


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
    groups = groups_html(records)
    n = len(records)
    n_measures = sum(1 for r in records if r.get("role") not in HIDDEN_ROLES)
    geo_names = sorted({g[0] for r in records for g in r["geographies"]},
                       key=lambda g: geo_sort_key((g, "")))
    options = "".join(f'<option value="{e(g)}">{e(g)}</option>' for g in geo_names)
    topic_names = sorted({t for r in records for t in r.get("topics", [])}, key=str.casefold)
    topic_options = "".join(f'<option value="{e(t)}">{e(t)}</option>' for t in topic_names)
    topic_filter = (f'\n    <span class="field"><label for="var-topic">Topic</label>\n    <select id="var-topic">'
                    f'<option value="">All</option>{topic_options}</select></span>') if topic_names else ""
    topic_note = (" Topics are assigned automatically from each variable's dataset and "
                  "description, so a few may be loose. ID and time variables have no topic."
                  ) if topic_names else ""
    missing_html = ""
    if missing:
        items = "".join(f"<li><strong>{e(t)}</strong> (study {e(sid)}). {e(why)}</li>"
                        for sid, t, why in missing)
        missing_html = ("\n  <p>These published datasets have no variables listed:</p>"
                        f'\n  <ul>{items}</ul>')
    # One line rather than tiles, so the search box is near the top of the page.
    stats = stats_line_html([
        (f"{n:,}", "variables", ""),
        (f"{n_datasets:,}", "datasets with variables",
         f"of {n_published:,} published" if n_published else ""),
        (str(len(geo_names)), "geography levels", ""),
        (f"{n_measures:,}", "measures", f"plus {n - n_measures:,} ID and time variables"),
    ])
    dataset_opts = "".join(
        f'<option value="{e(ids)}">{e(name)}</option>'
        for ids, name in dataset_options({r["study_id"]: r["title"] for r in records}))
    datasets = {r["study_id"]: r for r in records}.values()
    year_options = "".join(f'<option value="{y}">{y}</option>' for y in years_in_use(list(datasets)))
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
{STYLE}{EXTRA_STYLE}</style>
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
    <input type="search" id="var-search" placeholder="For example: poverty, broadband, parks" aria-describedby="var-count">
  </div>
  <div class="filter-row">{topic_filter}
    <span class="field"><label for="var-dataset">Dataset</label>
    <select id="var-dataset"><option value="">All</option>{dataset_opts}</select></span>
    <span class="field"><label for="var-geo">Geography</label>
    <select id="var-geo"><option value="">All</option>{options}</select></span>
    <span class="field"><label for="var-year">Year</label>
    <select id="var-year"><option value="">All</option>{year_options}</select></span>
    <label class="check"><input type="checkbox" id="var-ids"> Show ID and time variables</label>
  </div>
  <p class="filter-count" id="var-count" aria-live="polite">Showing all {n} variables</p>
  <div class="table-scroll">
    <table class="vars">
      <caption class="visually-hidden">Variables in published NaNDA datasets, grouped by dataset and sorted by dataset title</caption>
      <colgroup><col><col class="col-label"><col><col class="col-topics"><col></colgroup>
      <thead>
        <tr>
          <th scope="col">Variable</th>
          <th scope="col">Description</th>
          <th scope="col">Geographies</th>
          <th scope="col">Topics</th>
          <th scope="col">Type</th>
        </tr>
      </thead>
{groups}
    </table>
  </div>
</section>

<section aria-labelledby="about-heading">
  <h2 id="about-heading">About this list</h2>
  <p>Variables are grouped under their dataset. Each row is one variable in one dataset, taken from that dataset's data dictionary. Geographies list every data file the variable appears in, with its boundary year where the file states one.{topic_note} See the <a href="inventory.html">dataset inventory</a> for every published dataset.</p>{missing_html}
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
  const dataset = document.getElementById("var-dataset");
  const yearSel = document.getElementById("var-year");
  const groups = Array.from(document.querySelectorAll("tbody.ds-group"));
  const hidden = {list(HIDDEN_ROLES)!r};
  // ?dataset=<study ID> (the inventory page links here that way) picks the dataset.
  const wanted = new URLSearchParams(location.search).get("dataset");
  // An option can hold several study IDs ("1,2"); pick the one that lists the wanted ID.
  const exact = wanted && Array.from(dataset.options).find(function (o) {{ return o.value === wanted; }});
  const match = exact || (wanted && Array.from(dataset.options).find(function (o) {{ return o.value.split(",").includes(wanted); }}));
  // A link from the inventory shows just its own dataset, even when the option it picks covers
  // two; choosing from the dropdown clears that.
  let only = match && !exact ? wanted : "";
  if (match) dataset.value = match.value;
  function apply() {{
    const q = search.value.trim().toLowerCase();
    const g = geo.value;
    const t = topic ? topic.value : "";
    const d = dataset.value;
    const y = yearSel.value ? Number(yearSel.value) : null;
    // Each word must match. A four-digit word also finds datasets whose years cover it, so
    // "education 2010" finds 2003-2017.
    const words = q ? q.split(/\\s+/) : [];
    let shown = 0;
    groups.forEach(function (grp) {{
      const covers = function (yr) {{
        return grp.dataset.start && Number(grp.dataset.start) <= yr && yr <= Number(grp.dataset.end);
      }};
      const inSet = (only ? grp.dataset.study === only : (!d || d.split(",").includes(grp.dataset.study))) && (y === null || covers(y));
      // Words that match the dataset's title, study ID, or years match all of its variables.
      const groupHit = words.map(function (w) {{
        return grp.dataset.search.includes(w) || (/^\\d{{4}}$/.test(w) && covers(Number(w)));
      }});
      let inGroup = 0;
      grp.querySelectorAll("tr[data-role]").forEach(function (r) {{
        const ok = inSet && words.every(function (w, k) {{ return groupHit[k] || r.dataset.search.includes(w); }}) &&
                   (!g || r.dataset.geo.split("|").includes(g)) &&
                   (!t || r.dataset.topics.split("|").includes(t)) &&
                   (ids.checked || !hidden.includes(r.dataset.role));
        r.classList.toggle("row-hidden", !ok);
        if (ok) inGroup++;
      }});
      grp.classList.toggle("row-hidden", inGroup === 0);
      shown += inGroup;
    }});
    count.textContent = "Showing " + shown + " variable" + (shown === 1 ? "" : "s") +
      (ids.checked ? "" : " (ID and time variables hidden)");
  }}
  dataset.addEventListener("change", function () {{
    only = "";
    const url = new URL(location.href);
    if (dataset.value) url.searchParams.set("dataset", dataset.value);
    else url.searchParams.delete("dataset");
    history.replaceState(null, "", url);
    apply();
  }});
  search.addEventListener("input", apply);
  geo.addEventListener("change", apply);
  if (topic) topic.addEventListener("change", apply);
  yearSel.addEventListener("change", apply);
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
