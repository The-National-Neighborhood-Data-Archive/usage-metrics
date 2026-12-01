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
