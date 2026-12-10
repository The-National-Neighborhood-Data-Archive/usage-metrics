"""The variable search page is built from public_inventory/ (datasets, variables, variable_files)."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import build_variables_page as bvp  # noqa: E402


def write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def make_input(tmp_path: Path) -> Path:
    src = tmp_path / "public_inventory"
    src.mkdir()
    write(src / "datasets.csv", [
        {"study_id": "1", "title": bvp.NANDA_PREFIX + "Parks <test>", "doi_url": "https://doi.org/P",
         "landing_url": ""},
    ])
    write(src / "variables.csv", [
        {"study_id": "1", "variable": "zcta20", "label": "ZCTA", "type": "string",
         "role": "geography id", "notes": ""},
        {"study_id": "1", "variable": "count_parks", "label": "Number of parks", "type": "decimal",
         "role": "measure", "notes": "0: none\\n1: some"},
        {"study_id": "9", "variable": "orphan", "label": "Not published", "type": "decimal",
         "role": "measure", "notes": ""},
    ])
    write(src / "variable_files.csv", [
        {"study_id": "1", "variable": "count_parks", "file": "f_zcta", "geography": "ZCTA", "vintage": "2020"},
        {"study_id": "1", "variable": "count_parks", "file": "f_tract", "geography": "Census Tract", "vintage": "2010"},
        {"study_id": "1", "variable": "zcta20", "file": "f_zcta", "geography": "ZCTA", "vintage": "2020"},
    ])
    return src


def test_page_lists_variables_with_geographies(tmp_path):
    src = make_input(tmp_path)
    out = tmp_path / "docs"
    assert bvp.build(src, out, built="2026-12-01") == 2
    page = (out / "variables.html").read_text(encoding="utf-8")
    assert "Variables in 1 datasets" in page
    assert "Parks &lt;test&gt;" in page and "<test>" not in page
    assert "<li>Census Tract 2010</li><li>ZCTA 2020</li>" in page
    assert 'data-geo="Census Tract|ZCTA"' in page
    assert "0: none<br>1: some" in page
    assert "orphan" not in page
    assert (out / "inventory-data" / "variables.csv").exists()
    assert (out / "inventory-data" / "variable_files.csv").exists()


def test_no_variables_csv_skips_page(tmp_path):
    src = make_input(tmp_path)
    (src / "variables.csv").unlink()
    assert bvp.build(src, tmp_path / "docs") is None
    assert not (tmp_path / "docs" / "variables.html").exists()


def test_topic_filter_column_and_download(tmp_path):
    src = make_input(tmp_path)
    write(src / "variable_topics.csv", [
        {"study_id": "1", "variable": "count_parks", "topic": "Parks and Recreation"},
        {"study_id": "1", "variable": "count_parks", "topic": "Health Care"},
    ])
    out = tmp_path / "docs"
    bvp.build(src, out, built="2026-12-10")
    page = (out / "variables.html").read_text(encoding="utf-8")
    assert '<label for="var-topic">Topic</label>' in page
    # Options in alphabetical order, after All.
    assert ('<option value="">All</option><option value="Health Care">Health Care</option>'
            '<option value="Parks and Recreation">Parks and Recreation</option>') in page
    assert 'data-topics="Health Care|Parks and Recreation"' in page
    assert "<td>Health Care, Parks and Recreation</td>" in page
    assert '<th scope="col">Topics</th>' in page
    # The ID variable has no topic.
    assert 'data-role="geography id" data-geo="ZCTA" data-topics=""' in page
    assert "assigned automatically" in page
    assert "variable_topics.csv" in page
    assert (out / "inventory-data" / "variable_topics.csv").exists()


def test_topics_are_searchable(tmp_path):
    src = make_input(tmp_path)
    write(src / "variable_topics.csv", [
        {"study_id": "1", "variable": "count_parks", "topic": "Parks and Recreation"}])
    records, _ = bvp.load(src)
    row = bvp.row_html(next(r for r in records if r["variable"] == "count_parks"))
    assert "parks and recreation" in row.split('data-search="')[1]


def test_no_variable_topics_csv_builds_without_topic_filter(tmp_path):
    src = make_input(tmp_path)
    out = tmp_path / "docs"
    assert bvp.build(src, out, built="2026-12-10") == 2
    page = (out / "variables.html").read_text(encoding="utf-8")
    assert 'id="var-topic"' not in page
    assert "variable_topics.csv" not in page
    assert not (out / "inventory-data" / "variable_topics.csv").exists()


def test_variables_grouped_by_dataset_with_dataset_filter(tmp_path):
    src = make_input(tmp_path)
    out = tmp_path / "docs"
    bvp.build(src, out, built="2026-12-10")
    page = (out / "variables.html").read_text(encoding="utf-8")
    # The title is written once, on the group's heading row, and searched there.
    assert page.count("Parks &lt;test&gt;</a>") == 1
    assert '<tbody class="ds-group" id="study-1" data-study="1" data-search="parks &lt;test&gt; 1">' in page
    assert '<th scope="rowgroup" colspan="5">' in page
    assert '<th scope="col">Dataset</th>' not in page
    assert ('<label for="var-dataset">Dataset</label>\n    <select id="var-dataset"><option value="">All'
            '</option><option value="1">Parks &lt;test&gt;</option></select></span>') in page
    assert 'URLSearchParams(location.search).get("dataset")' in page
    row = page.split('data-role="measure"')[1].split("</tr>")[0]
    assert "parks &lt;test&gt;" not in row.split('data-search="')[1].split('"')[0]


def test_short_names_drop_geography_and_years_unless_needed():
    names = bvp.short_names({
        "1": "Crimes by County, United States, 2002-2014",
        "2": "Essential Workers by Census Tract and ZIP Code Tabulation Area, United States, 2016-2020",
        "3": "Essential Workers by Census Tract and ZIP Code Tabulation Area, United States, 2018-2022",
        "4": "Education and Training Services by Census Tract, United States, 2003-2017",
        "5": "Education and Training Services by ZIP Code Tabulation Area, United States, 2003-2017",
        "6": "PRISM Climate of Census Tracts, United States, 1981-2024",
        "7": "School District Characteristics and School Counts by Census Tract, ZIP Code Tabulation Area, and School District, 2000-2018",
        "8": "Something Unusual",
    })
    assert names == {
        "1": "Crimes",
        "2": "Essential Workers, 2016-2020",
        "3": "Essential Workers, 2018-2022",
        "4": "Education and Training Services (Census Tract)",
        "5": "Education and Training Services (ZIP Code Tabulation Area)",
        "6": "PRISM Climate",
        "7": "School District Characteristics and School Counts",
        "8": "Something Unusual",
    }


def test_year_filter_and_group_years(tmp_path):
    src = make_input(tmp_path)
    rows = list(csv.DictReader(open(src / "datasets.csv", encoding="utf-8")))
    for r in rows:
        r.update(years_start="2018", years_end="2020")
    write(src / "datasets.csv", rows)
    out = tmp_path / "docs"
    bvp.build(src, out, built="2026-12-10")
    page = (out / "variables.html").read_text(encoding="utf-8")
    assert 'data-search="parks &lt;test&gt; 1" data-start="2018" data-end="2020">' in page
    assert ('<select id="var-year"><option value="">All</option><option value="2020">2020</option>'
            '<option value="2019">2019</option><option value="2018">2018</option></select>') in page
    assert r"(/^\d{4}$/.test(w) && covers(Number(w)))" in page
