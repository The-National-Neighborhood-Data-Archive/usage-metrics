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
