"""Fingerprinting the R&DE hours page.

The page is prose, so a parser for it would be guesswork that rots silently.
config/halls.json is transcribed by hand instead, and this watches for the day
the transcription goes stale.
"""

from __future__ import annotations

import json

from bsdm import hours as hourslib

PAGE = """<html><head><style>.x{color:red}</style></head><body>
<h1>Dining Locations &amp; Hours</h1>
<p>Fall Hours Begin Friday, September 18th</p>

<p>Arrillaga: Dinner 5:00pm - 8:00pm</p>
<script>analytics()</script>
<h2>Meet Your Dining Team</h2>
<p>Everything past here is promotional.</p>
</body></html>"""


class TestHoursText:
    def test_takes_the_hours_section_and_nothing_after_it(self):
        text = hourslib.fetch_hours_text(html=PAGE)
        assert text.startswith("Dining Locations & Hours")
        assert "Fall Hours Begin" in text
        assert "Meet Your Dining Team" not in text
        assert "promotional" not in text

    def test_drops_script_and_style(self):
        """Neither says anything about when a hall is open, and both change on
        their own schedule."""
        text = hourslib.fetch_hours_text(html=PAGE)
        assert "analytics" not in text and "color:red" not in text

    def test_collapses_the_blank_lines_the_markup_leaves(self):
        assert "\n\n" not in hourslib.fetch_hours_text(html=PAGE)

    def test_a_page_without_the_markers_is_kept_whole(self):
        """Better a fingerprint of too much than of nothing: the markers moving
        is itself a change worth being told about."""
        text = hourslib.fetch_hours_text(html="<html><body><p>Closed</p></body></html>")
        assert text == "Closed"


class TestCheck:
    def test_the_first_run_records_a_baseline(self, tmp_path):
        path = tmp_path / "hours_snapshot.json"
        result = hourslib.check(path, html=PAGE)
        assert result["first_run"] and not result["changed"]
        assert json.loads(path.read_text())["sha256"] == result["sha256"]

    def test_an_unchanged_page_is_quiet(self, tmp_path):
        path = tmp_path / "hours_snapshot.json"
        hourslib.check(path, html=PAGE)
        result = hourslib.check(path, html=PAGE)
        assert not result["changed"] and not result["first_run"]

    def test_a_changed_page_is_reported(self, tmp_path):
        path = tmp_path / "hours_snapshot.json"
        first = hourslib.check(path, html=PAGE)
        result = hourslib.check(path, html=PAGE.replace("5:00pm", "5:30pm"))
        assert result["changed"]
        assert result["previous_sha256"] == first["sha256"] != result["sha256"]

    def test_a_change_does_not_move_the_baseline_by_itself(self, tmp_path):
        """`make hours-accept` is a decision someone makes after editing
        config/halls.json, so the diff stays available until they do."""
        path = tmp_path / "hours_snapshot.json"
        hourslib.check(path, html=PAGE)
        before = path.read_text()
        hourslib.check(path, html=PAGE.replace("5:00pm", "5:30pm"))
        assert path.read_text() == before

    def test_accepting_it_does(self, tmp_path):
        path = tmp_path / "hours_snapshot.json"
        hourslib.check(path, html=PAGE)
        moved = PAGE.replace("5:00pm", "5:30pm")
        hourslib.check(path, html=moved, update=True)
        assert not hourslib.check(path, html=moved)["changed"]


def test_diff_says_so_when_there_is_no_baseline(tmp_path):
    assert hourslib.diff(tmp_path / "missing.json") == "(no snapshot yet)"


RDE_HTML = """<html><head><title>Dining Locations &amp; Hours | Stanford R&amp;DE</title></head>
<body>
<header><nav>Top header navigation</nav></header>
<main>
  <div class="field--name-field-content-top-banner">
    <div class="paragraph paragraph--type--top-info-banner">
      <a href="/sites/default/files/2026-12/Winter_Break.pdf">
        View Winter Break Hours of Operation for Dining Halls, Cafés, and Markets
      </a>
    </div>
  </div>
  <div class="field--name-field-content-hero">
    <div class="paragraph paragraph--type--hero"><h1>DINING LOCATIONS &amp; HOURS</h1></div>
  </div>
  <div class="field--name-field-content">
    <div class="paragraph paragraph-bg-cardinal-red">
      <a href="/sites/default/files/2026-11/Specials.pdf">
        View Monday - Friday Dinner Specials at our Dining Halls for Nov 23 - Dec 4
      </a>
    </div>
    <div class="paragraph">
      <h2>Arrillaga Family Dining Commons</h2>
      <p>Fall Hours</p>
      <p>Dinner: 5:00 p.m. - 8:30 p.m.</p>
      <a href="https://maps.app.goo.gl/abc">489 Arguello Mall</a>
      <a href="#magnolia">Lakeside</a>
      <a href="/dining-hospitality/operations-calendar">Academic Calendar</a>
      <a href="http://rdeapps.stanford.edu/dininghallmenu/">View Daily Menus</a>
    </div>
    <div class="paragraph"><h2>Meet Your Dining Team</h2><p>Promo</p></div>
  </div>
</main>
<footer>Footer text</footer>
</body></html>"""


class TestRdeStructureAndAttachments:
    def test_strips_chrome_and_biweekly_specials_banner_while_keeping_top_holiday_banner(self):
        text = hourslib.fetch_hours_text(html=RDE_HTML)
        assert "Top header navigation" not in text
        assert "Footer text" not in text
        assert "Dinner Specials" not in text
        assert "View Winter Break Hours" in text
        assert "Arrillaga Family Dining Commons" in text
        assert "Meet Your Dining Team" not in text

    def test_biweekly_specials_banner_change_does_not_trigger_hours_change(self, tmp_path):
        snap = tmp_path / "hours_snapshot.json"
        hourslib.check(snap, html=RDE_HTML, fetcher=lambda u: (b"<html><body>Winter Break</body></html>", "text/html"))
        moved_specials = RDE_HTML.replace("Nov 23 - Dec 4", "Dec 7 - Dec 18")
        res = hourslib.check(snap, html=moved_specials, fetcher=lambda u: (b"<html><body>Winter Break</body></html>", "text/html"))
        assert not res["changed"]

    def test_finds_only_holiday_hours_links(self):
        links = hourslib.find_hours_links(RDE_HTML)
        assert links == [{
            "url": "https://rde.stanford.edu/sites/default/files/2026-12/Winter_Break.pdf",
            "label": "View Winter Break Hours of Operation for Dining Halls, Cafés, and Markets",
        }]

    def test_attachment_bytes_change_triggers_changed(self, tmp_path):
        snap = tmp_path / "hours_snapshot.json"
        hourslib.check(snap, html=RDE_HTML, fetcher=lambda u: (b"<html><body>Closed Dec 10</body></html>", "text/html"))
        res = hourslib.check(snap, html=RDE_HTML, fetcher=lambda u: (b"<html><body>Closed Dec 11</body></html>", "text/html"))
        assert res["changed"]
        assert "Closed Dec 11" in res["attachments"][0]["text"]

    def test_write_first_false_defers_snapshot_creation_until_update(self, tmp_path):
        snap = tmp_path / "hours_snapshot.json"
        res = hourslib.check(snap, html=PAGE, write_first=False)
        assert res["first_run"]
        assert not snap.exists()
        hourslib.check(snap, html=PAGE, update=True, bundle=res["bundle"])
        assert snap.exists()

    def test_extracts_pdf_tables_cleanly(self):
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        # Draw a small 2x2 grid table with text inside cells
        page.draw_rect(pymupdf.Rect(50, 50, 350, 110))
        page.draw_line((50, 80), (350, 80))
        page.draw_line((200, 50), (200, 110))
        page.insert_text((60, 70), "Dining Hall")
        page.insert_text((210, 70), "Closing")
        page.insert_text((60, 100), "Wilbur Dining")
        page.insert_text((210, 100), "After Dinner Dec 11")
        blob = doc.tobytes()

        extracted = hourslib.extract_attachment_text("https://x/wb.pdf", blob, "application/pdf")
        assert "Dining Hall | Closing" in extracted
        assert "Wilbur Dining | After Dinner Dec 11" in extracted

