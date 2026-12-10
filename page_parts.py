"""Pieces shared by the three public pages (usage dashboard, dataset inventory, variable
search): the navigation, and the summary tiles at the top of the inventory and variable pages.
Each build script calls nav_html() with its own file name, so the links stay the same on
every page and the current page is marked for screen readers."""

from __future__ import annotations

# Geography levels, smallest first, for sorting lists of geographies.
GEO_ORDER = ["Block Group", "Census Tract", "ZCTA", "ZIP", "School District", "County", "State"]

PAGES = (
    ("index.html", "Usage dashboard"),
    ("inventory.html", "Dataset inventory"),
    ("variables.html", "Variable search"),
)

NAV_CSS = """nav.site-nav ul { list-style: none; padding: 0; margin: 0.75rem 0 0; display: flex; gap: 1.5rem; flex-wrap: wrap; }
nav.site-nav a { font-weight: 700; }
nav.site-nav a[aria-current="page"] { text-decoration: none; color: var(--text); }
"""


def nav_html(current: str) -> str:
    """<nav> linking all three pages, with aria-current on `current` (a file name)."""
    current_attr = ' aria-current="page"'
    items = "\n".join(
        f'        <li><a href="{href}"{current_attr if href == current else ""}>{label}</a></li>'
        for href, label in PAGES)
    return f"""<nav class="site-nav" aria-label="NaNDA pages">
      <ul>
{items}
      </ul>
    </nav>"""


# Summary tiles at the top of the inventory and variable pages, styled like the usage
# dashboard's KPI cards.
STATS_CSS = """.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1rem; margin: 0 0 1.5rem;
  padding: 0; border: 0; background: transparent; box-shadow: none; }
.kpi { border: 1px solid var(--border); border-radius: 8px; padding: 1.25rem 1.5rem; background: #fff; }
.kpi dl { margin: 0; }
.kpi dt { margin: 0; color: var(--muted); font-size: 0.9rem; font-weight: 700; }
.kpi .kpi-value { margin: 0.35rem 0 0; font-size: 2rem; font-weight: 700; color: var(--text);
  font-variant-numeric: tabular-nums; line-height: 1.1; }
.kpi .kpi-note { margin: 0.5rem 0 0; font-size: 0.85rem; color: var(--muted); }
@media (max-width: 640px) { .kpi { padding: 1rem 1.1rem; } .kpi .kpi-value { font-size: 1.4rem; } }
"""


# One-line summary for the inventory and variable pages, so the search box sits near the top
# of the page instead of below a row of tiles. The usage dashboard keeps its tiles.
STATS_LINE_CSS = """.stats-line { list-style: none; display: flex; flex-wrap: wrap; gap: 0.25rem 1.5rem;
  margin: 0 0 1.25rem; padding: 0; color: var(--muted); }
.stats-line strong { color: var(--text); font-variant-numeric: tabular-nums; }
"""


def stats_line_html(items: list[tuple[str, str, str]]) -> str:
    """A one-line summary from (value, label, note) triples: "<strong>47</strong> published
    datasets (note)". The note may be empty. Everything is escaped here."""
    from html import escape as e
    lis = "".join(f"<li><strong>{e(value)}</strong> {e(label)}"
                  + (f" ({e(note)})" if note else "") + "</li>"
                  for value, label, note in items)
    return f'<ul class="stats-line" aria-label="Summary">{lis}</ul>'


def geo_levels_text(levels: set[str]) -> str:
    """'Block Group, Census Tract, County', smallest first."""
    order = {g: i for i, g in enumerate(GEO_ORDER)}
    return ", ".join(sorted(levels, key=lambda g: (order.get(g, len(GEO_ORDER)), g)))


def stats_html(tiles: list[tuple[str, str, str]]) -> str:
    """A row of summary tiles from (label, value, note) triples; the note may be empty.
    Values and notes are escaped here."""
    from html import escape as e
    cards = []
    for label, value, note in tiles:
        note_html = f'\n      <dd class="kpi-note">{e(note)}</dd>' if note else ""
        cards.append(f"""  <div class="kpi">
    <dl>
      <dt>{e(label)}</dt>
      <dd class="kpi-value">{e(value)}</dd>{note_html}
    </dl>
  </div>""")
    return '<section class="kpis" aria-label="Summary">\n' + "\n".join(cards) + "\n</section>"
