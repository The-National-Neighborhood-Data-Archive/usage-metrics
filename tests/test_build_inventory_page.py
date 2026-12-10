"""The public inventory page is built from public_inventory/ (three tidy CSVs)."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import build_inventory_page as bip  # noqa: E402


def write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def make_input(tmp_path: Path) -> Path:
    src = tmp_path / "public_inventory"
    src.mkdir()
    base = {"publication_route": "curated", "archive": "ICPSR", "version": "V1",
            "version_date": "2024-10-14", "landing_url": "https://icpsr/x",
            "years_start": "2004", "years_end": "2022"}
    write(src / "datasets.csv", [
        {**base, "study_id": "2", "title": bip.NANDA_PREFIX + "Zoning <test>", "doi": "10.3886/Z",
         "doi_url": "https://doi.org/10.3886/Z", "citation": "Doe, Jane. Zoning."},
        {**base, "study_id": "1", "title": bip.NANDA_PREFIX + "Air Quality", "doi": "10.3886/A",
         "doi_url": "https://doi.org/10.3886/A", "citation": "Roe, Ann. Air.",
         "archive": "openICPSR", "years_end": "2004"},
    ])
    write(src / "authors.csv", [
        {"study_id": "2", "author_order": "2", "author": "Second Author"},
        {"study_id": "2", "author_order": "1", "author": "First Author"},
    ])
    write(src / "geographies.csv", [
        {"study_id": "2", "geography": "ZCTA", "vintage": "2020", "unique_id": "zcta20"},
        {"study_id": "2", "geography": "Census Tract", "vintage": "2010", "unique_id": "tract_fips10"},
    ])
    write(src / "coverage.csv", [
        {"study_id": "2", "area": "Puerto Rico"},
        {"study_id": "2", "area": "48 states and DC"},
        {"study_id": "2", "area": "Alaska"},
        {"study_id": "2", "area": "Hawaii"},
    ])
    return src


def test_load_joins_and_sorts_by_title_without_prefix(tmp_path):
    records = bip.load(make_input(tmp_path))
    assert [r["study_id"] for r in records] == ["1", "2"]
    assert records[1]["authors"] == ["First Author", "Second Author"]
    assert records[1]["geographies"] == ["Census Tract 2010", "ZCTA 2020"]
    assert records[0]["authors"] == [] and records[0]["geographies"] == []
    assert records[1]["areas"] == ["48 states and DC", "Alaska", "Hawaii", "Puerto Rico"]
    assert records[0]["areas"] == []


def test_build_writes_page_and_downloads(tmp_path):
    out = tmp_path / "docs"
    assert bip.build(make_input(tmp_path), out, built="2026-12-01") == 2
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert "2 published datasets" in page
    assert "Zoning &lt;test&gt;" in page and "<test>" not in page
    assert "First Author, Second Author" in page
    assert "Doe, Jane. Zoning." in page
    assert "2004–2022" in page and ">2004<" in page
    assert 'id="inv-archive"' not in page and '>Archive</th>' not in page
    assert 'data-start="2004" data-end="2022"' in page
    for t in bip.TABLES:
        assert (out / bip.DOWNLOAD_DIR_NAME / f"{t}.csv").exists()


def test_years_text():
    assert bip.years_text("2004", "2022") == "2004–2022"
    assert bip.years_text("2004", "2004") == "2004"
    assert bip.years_text("", "") == ""


def test_coverage_text_folds_fifty_states():
    assert bip.coverage_text(["48 states and DC", "Alaska", "Hawaii", "Puerto Rico",
                              "Other US territories"]) == \
        "50 states and DC, Puerto Rico, other US territories"
    assert bip.coverage_text(["48 states and DC", "Hawaii"]) == "48 states and DC, Hawaii"
    assert bip.coverage_text(["48 states and DC"]) == "48 states and DC"
    assert bip.coverage_text([]) == ""


def test_coverage_text_counts_named_states():
    assert bip.coverage_text(["Alaska", "Arizona", "District of Columbia", "Hawaii",
                              "Michigan"]) == "4 states and DC"
    assert bip.coverage_text(["Michigan"]) == "1 state"
    assert bip.coverage_text(["District of Columbia"]) == "DC"
    assert bip.coverage_text(["Michigan", "Puerto Rico"]) == "1 state, Puerto Rico"


def test_coverage_shown_and_searchable(tmp_path):
    out = tmp_path / "docs"
    bip.build(make_input(tmp_path), out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert '<th scope="col">Coverage</th>' in page
    assert "<td>50 states and DC, Puerto Rico</td>" in page
    zoning = next(line for line in page.splitlines() if "data-search=" in line and "zoning" in line)
    assert "puerto rico" in zoning and "alaska" in zoning and "50 states" in zoning


def test_state_names_find_covering_datasets(tmp_path):
    out = tmp_path / "docs"
    bip.build(make_input(tmp_path), out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    rows = [line for line in page.splitlines() if "data-search=" in line]
    zoning = next(line for line in rows if "zoning" in line)
    other = next(line for line in rows if "zoning" not in line)
    # 48 states and DC: each state and DC is named; territories are not.
    assert "colorado" in zoning and "district of columbia" in zoning
    assert "guam" not in zoning
    # A dataset with no coverage listed gets no state names.
    assert "colorado" not in other


def test_load_without_coverage_file(tmp_path):
    src = make_input(tmp_path)
    (src / "coverage.csv").unlink()
    assert all(r["areas"] == [] for r in bip.load(src))


def test_partial_coverage_reaches_the_page(tmp_path):
    src = make_input(tmp_path)
    write(src / "coverage.csv", [
        {"study_id": "1", "area": "Alaska"},
        {"study_id": "1", "area": "Colorado"},
        {"study_id": "1", "area": "District of Columbia"},
    ])
    rec = next(r for r in bip.load(src) if r["study_id"] == "1")
    assert rec["areas"] == ["Alaska", "Colorado", "District of Columbia"]
    assert "2 states and DC" in bip.row_html(rec)


def add_topics_and_descriptions(src: Path) -> None:
    write(src / "topics.csv", [
        {"study_id": "2", "topic": "Pollution"},
        {"study_id": "2", "topic": "Housing and Mortgages"},
        {"study_id": "1", "topic": "Pollution"},
    ])
    rows = list(csv.DictReader(open(src / "datasets.csv", encoding="utf-8")))
    for r in rows:
        r["description"] = "Zoning rules by block" if r["study_id"] == "2" else ""
    write(src / "datasets.csv", rows)


def test_topics_loaded_and_rendered(tmp_path):
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    records = {r["study_id"]: r for r in bip.load(src)}
    assert records["2"]["topics"] == ["Pollution", "Housing and Mortgages"]
    assert records["1"]["topics"] == ["Pollution"]
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert '<th scope="col">Topics</th>' in page
    assert "Pollution, Housing and Mortgages" in page
    zoning = next(line for line in page.splitlines() if "data-search=" in line and "zoning" in line)
    assert 'data-topics="Pollution|Housing and Mortgages"' in zoning
    assert "housing and mortgages" in zoning          # topic names are searchable
    assert 'aria-label="Filter by topic"' in page


def test_topic_buttons_only_for_topics_in_use(tmp_path, capsys):
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    # The button list the page script builds from: alphabetical, only topics in use.
    assert 'const topics = ["Housing and Mortgages", "Pollution"];' in page
    assert bip.topics_in_use(bip.load(src)) == ["Housing and Mortgages", "Pollution"]
    printed = capsys.readouterr().out
    assert "Food Access" in printed                   # an approved topic with no button


def test_dataset_with_two_topics_is_under_both(tmp_path):
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    records = bip.load(src)
    assert [r["study_id"] for r in records if "Pollution" in r["topics"]] == ["1", "2"]
    assert [r["study_id"] for r in records if "Housing and Mortgages" in r["topics"]] == ["2"]


def test_description_shown_and_searchable(tmp_path):
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert '<p class="description">Zoning rules by block</p>' in page
    zoning = next(line for line in page.splitlines() if "data-search=" in line and "zoning" in line)
    assert "zoning rules by block" in zoning
    # A blank description shows nothing, not a placeholder.
    air_row = page.split("Air Quality</a>")[1].split("</tr>")[0]
    assert 'class="description"' not in air_row
    assert page.count('class="description"') == 1


def test_load_without_topics_file(tmp_path):
    src = make_input(tmp_path)
    assert all(r["topics"] == [] for r in bip.load(src))


def test_downloads_column_from_dashboard_figures(tmp_path):
    src = make_input(tmp_path)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01", downloads={"2": 12345})
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert 'data-type="num">Downloads</button></th>' in page
    assert '<td class="num" data-sort="12345">' in page
    assert '<a href="index.html#study-2">12,345<span class="visually-hidden"> downloads' in page
    assert "How this is calculated" in page and 'index.html#methodology-heading' in page
    # A listed dataset the snapshot does not have yet shows Not available, unlinked.
    air_row = page.split("Air Quality</a>")[1].split("</tr>")[0]
    assert "Not available" in air_row and "index.html#study-1" not in air_row


def test_downloads_not_available_without_a_snapshot(tmp_path):
    assert bip.load_downloads(tmp_path / "empty", tmp_path / "inventory.csv") is None
    src = make_input(tmp_path)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01", downloads=None)
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert page.count("Not available") >= 2
    assert "index.html#study-" not in page


def test_workbook_has_five_sheets_matching_the_csvs(tmp_path):
    import openpyxl
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01", downloads={"2": 7})
    wb = openpyxl.load_workbook(out / bip.DOWNLOAD_DIR_NAME / "nanda-dataset-inventory.xlsx")
    assert wb.sheetnames == ["Datasets", "Authors", "Geographies", "Coverage", "Topics"]
    ws = wb["Datasets"]
    assert [c.value for c in ws[1]] == ["Study ID", "Title", "Description", "Topics", "Authors",
                                        "Years", "Geographies", "Coverage", "Version", "Version date",
                                        "DOI", "DOI URL", "Landing URL", "Downloads", "Citation"]
    assert ws.max_row == 3 and ws.freeze_panes == "A2" and ws["A1"].font.bold
    rows = {ws.cell(r, 1).value: [ws.cell(r, c).value for c in range(1, 16)] for r in (2, 3)}
    assert rows[2][3] == "Pollution, Housing and Mortgages" and rows[2][13] == 7
    assert rows[1][13] == "Not available"
    for name in ("authors", "geographies", "coverage", "topics"):
        n_csv = len(list(csv.DictReader(open(src / f"{name}.csv", encoding="utf-8"))))
        assert wb[name.capitalize()].max_row == n_csv + 1


def test_download_section_lists_workbook_and_five_csvs(tmp_path):
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    assert "nanda-dataset-inventory.xlsx" in page
    assert "Five CSV files" in page and "topics.csv" in page
    assert "topics" in bip.TABLES
    assert (out / bip.DOWNLOAD_DIR_NAME / "topics.csv").exists()


def test_topic_buttons_sort_like_the_website(tmp_path):
    # Case-insensitive: Community and Civic Life comes before COVID-19, as on the website.
    src = make_input(tmp_path)
    write(src / "topics.csv", [{"study_id": "1", "topic": "COVID-19"},
                               {"study_id": "2", "topic": "Community and Civic Life"},
                               {"study_id": "2", "topic": "Arts and Entertainment"}])
    assert bip.topics_in_use(bip.load(src)) == ["Arts and Entertainment", "Community and Civic Life", "COVID-19"]


def test_workbook_is_byte_identical_across_builds(tmp_path, monkeypatch):
    import time
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    a, b = tmp_path / "a", tmp_path / "b"
    bip.build(src, a, built="2026-12-01", downloads={"2": 7})
    # The second build runs "a minute later", so a clock time in the file would show.
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 60)
    bip.build(src, b, built="2026-12-01", downloads={"2": 7})
    name = bip.DOWNLOAD_DIR_NAME + "/" + bip.WORKBOOK_NAME
    assert (a / name).read_bytes() == (b / name).read_bytes()
    # openpyxl writes the save's clock time as the modified date; the build sets it back.
    import zipfile
    core = zipfile.ZipFile(a / name).read("docProps/core.xml").decode()
    assert ">2026-12-01T00:00:00Z</dcterms:modified>" in core


def test_workbook_numbers_are_numbers_and_missing_downloads_say_so(tmp_path):
    import openpyxl
    src = make_input(tmp_path)
    add_topics_and_descriptions(src)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01", downloads={"2": 7})
    wb = openpyxl.load_workbook(out / bip.DOWNLOAD_DIR_NAME / bip.WORKBOOK_NAME)
    ws = wb["Datasets"]
    rows = {ws.cell(r, 1).value: [ws.cell(r, c).value for c in range(1, 16)] for r in (2, 3)}
    assert rows[1][13] == "Not available" and rows[2][13] == 7
    assert wb["Authors"].cell(2, 1).value == 2 and wb["Authors"].cell(2, 2).value == 2
    assert wb["Geographies"].cell(2, 3).value == 2020


def test_load_downloads_matches_the_dashboard_total(tmp_path):
    import pandas as pd
    import build_dashboard as bd
    data = tmp_path / "data"
    data.mkdir()
    pd.DataFrame({"study_id": [38528, 999900], "dataset_title": ["A", "B"],
                  "total_downloads": [100, 5]}).to_csv(data / "nanda_usage_stats_latest.csv", index=False)
    # A history row for 38528 that sums above the reported total: the dashboard uses the history sum.
    pd.DataFrame({"study_id": [38528, 38528], "year": [2024, 2024], "month": [1, 2],
                  "data_downloads": [60, 50], "documentation_downloads": [0, 0],
                  "total_downloads": [60, 50], "timestamp": ["t", "t"]}
                 ).to_csv(data / "nanda_usage_timeseries_2024-03-01.csv", index=False)
    inv = tmp_path / "inventory.csv"
    pd.DataFrame({"study_id": [38528], "archive": ["ICPSR"], "deposit_via": ["legacy"],
                  "status": ["published"], "title": ["A"], "version": ["V1"],
                  "version_date": ["1/1/2024"], "doi": ["10.3886/ICPSR38528"], "url": ["u"]}
                 ).to_csv(inv, index=False)
    downloads = bip.load_downloads(data, inv)
    assert downloads == {"38528": 110, "999900": 5}
    current = bd.load_current(data, inv).set_index("study_id")
    assert int(current.loc[38528, "total_downloads"]) == downloads["38528"]
    row = {"study_id": 38528, "title": "A", "doi": "", "url": "", "version": "", "archive": "ICPSR",
           "pub_status": "published", "total": int(current.loc[38528, "total_downloads"]),
           "delta": None, "users": None, "pubs": None, "views": None, "earlier": None, "current": None}
    assert 'data-sort="110"' in bd.study_row_html(row, curated=True)


def test_search_text_uses_straight_quotes(tmp_path):
    src = make_input(tmp_path)
    rows = list(csv.DictReader(open(src / "datasets.csv", encoding="utf-8")))
    for r in rows:
        r["description"] = "Veteran’s organizations, “essential” businesses" if r["study_id"] == "2" else ""
    write(src / "datasets.csv", rows)
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    zoning = next(line for line in page.splitlines() if "data-search=" in line and "zoning" in line)
    assert "veteran&#x27;s organizations" in zoning and '&quot;essential&quot;' in zoning
    assert "Veteran’s organizations" in page            # the shown text keeps the website's quotes


def test_geography_and_year_filters(tmp_path):
    out = tmp_path / "docs"
    bip.build(make_input(tmp_path), out, built="2026-12-10")
    page = (out / "inventory.html").read_text(encoding="utf-8")
    # Hidden until the script runs, so a page without JavaScript shows no dead controls.
    assert '<div class="more-filters" id="more-filters" hidden>' in page
    assert '<label for="inv-geo">Geography</label>' in page
    assert '<label for="inv-year">Year</label>' in page
    # Geography options in NaNDA order (tract before ZCTA), without vintages.
    assert ('<select id="inv-geo"><option value="">All</option><option value="Census Tract">'
            'Census Tract</option><option value="ZCTA">ZCTA</option></select>') in page
    assert 'data-geo="Census Tract|ZCTA"' in page and 'data-geo=""' in page
    assert 'id="inv-clear">Clear filters</button>' in page


def test_years_in_use_newest_first_and_complete():
    records = [{"years_start": "2004", "years_end": "2006"}, {"years_start": "2010", "years_end": ""},
               {"years_start": "", "years_end": ""}]
    assert bip.years_in_use(records) == [2010, 2009, 2008, 2007, 2006, 2005, 2004]
    assert bip.years_in_use([]) == []


def test_rows_link_to_their_variables_and_sort(tmp_path):
    src = make_input(tmp_path)
    write(src / "variables.csv", [
        {"study_id": "2", "variable": "zoning_x", "label": "X", "type": "decimal",
         "role": "measure", "notes": ""}])
    out = tmp_path / "docs"
    bip.build(src, out, built="2026-12-01", downloads=None)
    page = (out / "inventory.html").read_text(encoding="utf-8")
    zoning = page.split("Zoning &lt;test&gt;</a>")[1].split("</tr>")[0]
    assert ('<a href="variables.html?dataset=2">Browse its variables<span class="visually-hidden">'
            ' in ') in zoning
    air = page.split("Air Quality</a>")[1].split("</tr>")[0]
    assert "variables.html?dataset=" not in air
    assert '<th scope="col" aria-sort="ascending"><button type="button" class="sort-btn"' in page
    assert '<td data-sort="20241014">V1' in page
    assert '<td data-sort="2004">' in page
    # The search box comes before the topic buttons, and the summary is one line.
    assert page.index('id="inv-search"') < page.index('id="topic-filter"')
    assert '<ul class="stats-line" aria-label="Summary">' in page and 'class="kpi"' not in page
