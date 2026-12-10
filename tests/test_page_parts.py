"""Shared navigation and summary tiles on the three public pages."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import build_inventory_page as bip  # noqa: E402
from page_parts import geo_levels_text, nav_html, stats_html  # noqa: E402


def test_nav_links_all_three_pages_and_marks_current():
    nav = nav_html("index.html")
    for href in ("index.html", "inventory.html", "variables.html"):
        assert f'href="{href}"' in nav
    assert nav.count('aria-current="page"') == 1
    assert '<a href="index.html" aria-current="page">' in nav


def test_geo_levels_smallest_first():
    assert geo_levels_text({"County", "ZCTA", "Census Tract"}) == "Census Tract, ZCTA, County"


def test_stats_html_escapes_and_skips_empty_note():
    out = stats_html([("A <b>", "1,000", ""), ("B", "2", "note & more")])
    assert "A &lt;b&gt;" in out and "note &amp; more" in out
    assert out.count('class="kpi-note"') == 1


def test_inventory_summary_tiles():
    records = [
        {"archive": "ICPSR", "years_start": "2004", "years_end": "2022",
         "geo_levels": {"County"}},
        {"archive": "openICPSR", "years_start": "1990", "years_end": "", "geo_levels":
         {"Census Tract", "County"}},
    ]
    tiles = dict((label, (value, note)) for label, value, note in bip.summary_tiles(records))
    assert tiles["Published datasets"][0] == "2"
    assert tiles["Geography levels"] == ("2", "Census Tract, County")
    assert tiles["Years covered"][0] == "1990–2022"
    assert "ICPSR / openICPSR" not in tiles


def test_variable_page_lists_datasets_without_variables(tmp_path):
    import csv
    import build_variables_page as bvp
    with open(tmp_path / "datasets.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["study_id", "title"])
        w.writeheader()
        w.writerows([{"study_id": "1", "title": "Parks"}, {"study_id": "120088", "title": "Code"},
                     {"study_id": "9", "title": "Voting"}])
    missing = bvp.without_variables(tmp_path, [{"study_id": "1"}])
    assert missing == [("120088", "Code", bvp.NO_VARIABLES_REASON["120088"]),
                       ("9", "Voting", bvp.NOT_ON_FILE)]


def test_stats_line_escapes_and_skips_empty_note():
    from page_parts import stats_line_html
    out = stats_line_html([("47", "published datasets", ""), ("5", "levels <x>", "a & b")])
    assert out.startswith('<ul class="stats-line" aria-label="Summary">')
    assert "<li><strong>47</strong> published datasets</li>" in out
    assert "levels &lt;x&gt; (a &amp; b)" in out


def test_chart_summary_compares_the_latest_12_months():
    import build_dashboard as bd
    labels = [f"{2024 + (i // 12)}-{i % 12 + 1:02d}" for i in range(24)]
    values = [100] * 12 + [50] * 12
    text = bd.chart_trend_summary(labels, values)
    assert "The latest 12 months had 600 downloads, down from 1,200 in the 12 months before." in text
    assert "Trend is" not in text
    assert "latest 12 months" not in bd.chart_trend_summary(labels[:6], values[:6])
