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
    assert '<th scope="col" class="num">Downloads</th>' in page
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
    assert rows["2"][3] == "Pollution, Housing and Mortgages" and rows["2"][13] == 7
    assert rows["1"][13] is None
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
