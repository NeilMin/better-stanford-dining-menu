#!/usr/bin/env python3
"""Scrape the rolling menu window into data/menus/ and refresh the dish catalog.

Runs with no GPU and no local services, so it is what CI executes daily.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bsdm import hours as hourslib  # noqa: E402
from bsdm import hours_sync  # noqa: E402
from bsdm import menus as menuslib  # noqa: E402
from bsdm.catalog import build as build_catalog, summarize as summarize_catalog  # noqa: E402
from bsdm.llm import LLMError, Unavailable, pick as pick_llm  # noqa: E402
from bsdm.scrape import MenuScraper, Service  # noqa: E402
from bsdm import source as sourcelib  # noqa: E402
from bsdm import specials as specialslib  # noqa: E402
from bsdm.stations import analyze as analyze_stations  # noqa: E402
from bsdm import zh as zhlib  # noqa: E402

TZ = ZoneInfo("America/Los_Angeles")
CORE_MEALS = ("Breakfast", "Lunch", "Dinner")
log = logging.getLogger("update")


def load_config() -> dict:
    return json.loads((ROOT / "config" / "halls.json").read_text())


def scheduled_meals(hall: dict, day) -> set[str]:
    """Meals config/halls.json expects this hall to serve on `day`."""
    iso = day.isoformat()
    weekday = day.weekday()
    for sched in hall.get("schedules", []):
        if sched["from"] > iso:
            continue
        if sched.get("to") and sched["to"] < iso:
            continue
        if weekday in sched.get("days", []):
            return set(sched.get("meals", {}))
    return set()


def fetch_service_with_retry(
    scraper: MenuScraper,
    hall: dict,
    day: date,
    meal: str,
    expected: set[str],
    *,
    delay: float = 0.4,
    scraper_factory=None,
) -> tuple[Service, MenuScraper]:
    """Fetch one service, retrying on empty with a fresh session if the meal is expected."""
    svc = scraper.fetch(hall["menu_key"], day, meal)
    if not svc.dishes and meal in expected:
        log.info("  %s %s %s: expected but empty, retrying with fresh session...",
                 day, hall["id"], meal)
        factory = scraper_factory or (lambda: MenuScraper(delay=delay))
        fresh_scraper = factory()
        fresh_scraper.prime()
        fresh_svc = fresh_scraper.fetch(hall["menu_key"], day, meal)
        if fresh_svc.dishes:
            log.info("  %s %s %s: recovered %d dishes on retry",
                     day, hall["id"], meal, len(fresh_svc.dishes))
            return fresh_svc, fresh_scraper
        log.warning("  %s %s %s: scheduled but empty (verified)", day, hall["id"], meal)
    return svc, scraper


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--delay", type=float, default=0.4, help="seconds between requests")
    ap.add_argument("--all-meals", action="store_true",
                    help="probe Brunch on every day, not just as a canary")
    ap.add_argument("--halls", help="comma-separated hall ids to limit the scrape to")
    ap.add_argument("--skip-hours", action="store_true")
    ap.add_argument("--skip-specials", action="store_true")
    ap.add_argument("--llm", choices=["auto", "gemini", "claude"], default="auto",
                    help="LLM backend for syncing changed hours (default: auto)")
    ap.add_argument("--show-hours-diff", action="store_true",
                    help="print how the R&DE hours page differs from the snapshot and exit")
    ap.add_argument("--accept-hours", action="store_true",
                    help="record the current hours page as the new snapshot")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    if args.show_hours_diff:
        print(hourslib.diff(ROOT / "data" / "hours_snapshot.json") or "(no differences)")
        return 0
    if args.accept_hours:
        hourslib.check(ROOT / "data" / "hours_snapshot.json", update=True)
        print("Hours snapshot updated.")
        return 0

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s",
    )

    def active_halls(cfg: dict) -> list[dict]:
        items = [h for h in cfg["halls"] if h["active"]]
        if args.halls:
            wanted = {s.strip() for s in args.halls.split(",")}
            items = [h for h in items if h["id"] in wanted]
        return items

    config = load_config()

    # The hours page is fetched once before scraping and read for two things:
    # keeping config/halls.json in sync with any updated term/holiday schedules
    # (so scheduled_meals() is already current for the scrape below), and
    # discovering which specials calendar it is currently linking to.
    page = None
    if not (args.skip_hours and args.skip_specials):
        try:
            page = hourslib.fetch_page()
        except Exception as exc:  # network flakiness must not fail the menu run
            log.warning("Could not fetch the hours page: %s", exc)

    hours_checked = False
    hours_error: str | None = None
    if not args.skip_hours and page is not None:
        hours_checked = True
        snapshot_path = ROOT / "data" / "hours_snapshot.json"
        try:
            result = hourslib.check(snapshot_path, html=page, write_first=False)
            if result["first_run"] or result["changed"]:
                try:
                    sync_res = hours_sync.sync(
                        ROOT, result["bundle"], llm=pick_llm(args.llm, role="hours")
                    )
                except Unavailable as exc:
                    log.warning("!! R&DE hours page CHANGED (auto-sync unavailable: %s) -- re-check config/halls.json", exc)
                    log.warning("   run: python scripts/update.py --show-hours-diff")
                except (hours_sync.HoursSyncError, LLMError) as exc:
                    hours_error = str(exc)
                    log.warning("!! R&DE hours page CHANGED (auto-sync failed: %s) -- re-check config/halls.json", exc)
                    log.warning("   run: python scripts/update.py --show-hours-diff")
                else:
                    hourslib.check(snapshot_path, update=True, bundle=result["bundle"])
                    config = load_config()
                    if sync_res["changed_halls"]:
                        log.info("Hours synced from R&DE (%s); snapshot updated.",
                                 ", ".join(sync_res["changed_halls"]))
                    else:
                        log.info("Hours page changed (no schedule diff); snapshot updated.")
            else:
                log.info("Hours page unchanged.")
        except Exception as exc:
            log.warning("Hours check failed: %s", exc)

    halls = active_halls(config)

    scraper = MenuScraper(delay=args.delay)
    scraper.prime()
    days = scraper.available_days()
    log.info("Window: %s .. %s (%d days), %d halls", days[0], days[-1], len(days), len(halls))

    menus_dir = menuslib.live_dir(ROOT)
    menus_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(TZ).isoformat(timespec="seconds")

    total_services = total_dishes = 0

    for day in days:
        payload = {"date": day.isoformat(), "scraped_at": now, "halls": {}}
        for hall in halls:
            expected = scheduled_meals(hall, day)
            # Always probe the three core meals so a stale schedule can't hide a
            # service; Brunch is vestigial in the app, so it is only probed on the
            # first day of the window as a canary.
            meals = list(CORE_MEALS)
            if args.all_meals or day == days[0]:
                meals.append("Brunch")
            meals += [m for m in expected if m not in meals]

            served = {}
            for meal in meals:
                svc, scraper = fetch_service_with_retry(
                    scraper, hall, day, meal, expected, delay=args.delay
                )
                if not svc.dishes:
                    continue
                served[meal] = [d.to_dict() for d in svc.dishes]
                total_services += 1
                total_dishes += len(svc.dishes)


            if served:
                payload["halls"][hall["id"]] = served
            log.debug("  %s %s -> %s", day, hall["id"], ",".join(served) or "closed")

        out = menus_dir / f"{day.isoformat()}.json"
        out.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n")
        open_halls = len(payload["halls"])
        log.info("%s  %d halls open, %d services", day, open_halls,
                 sum(len(v) for v in payload["halls"].values()))

    # The window has rolled on, so days that have gone by leave live/ before
    # anything reads it. Nothing written above is a candidate: the scrape starts
    # at today.
    if moved := menuslib.archive_past(ROOT):
        log.info("Archived %d day(s): %s .. %s", len(moved),
                 moved[0].stem, moved[-1].stem)

    # Stations first: which entries are standing counters decides which dishes
    # need pictures, so the catalog is derived after the table exists.
    table = analyze_stations(menuslib.recent(ROOT))
    (ROOT / "data" / "stations.json").write_text(
        json.dumps(table, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    )
    n_stations = sum(len(m["stations"]) for h in table["halls"].values() for m in h.values())
    log.info("Stations: %d standing counters across %d halls (%d days of history)",
             n_stations, len(table["halls"]), table["days_analyzed"])

    # Specials live in a PDF poster that is replaced every fortnight and linked
    # only from that page, so an edition not saved while it is up is gone. A
    # poster we cannot read is still archived, and still must not cost us the
    # night's menus.
    specials_url: str | None = None
    specials_checked = False
    if not args.skip_specials and page is not None:
        specials_checked = True
        try:
            result = specialslib.update(ROOT, config, html=page)
            specials_url = result["url"]
            if not result["url"]:
                log.info("Specials: nothing linked from the banner on the hours page.")
            elif result["status"] == "not a pdf":
                log.info("Specials: the banner links %s, which is not a poster.", result["url"])
                specials_url = None   # to bsdm/source.py, the same as nothing linked
            elif result["status"] == "unchanged":
                log.info("Specials: unchanged (%d entries).", result["entries"])
            elif result["status"] == "unreadable":
                log.warning("!! Specials calendar could not be read: %s", result["error"])
                log.warning("   archived as data/specials/%s -- check the layout by hand:",
                            result["file"])
                log.warning("   python scripts/fetch_specials.py --dry-run data/specials/%s",
                            result["file"])
            else:
                log.info("Specials: %s calendar %s..%s, %d entries (%d tied to a hall)",
                         result["status"], result["from"], result["to"],
                         result["entries"], result["placed"])
                if result["unplaced_labels"]:
                    log.warning("   !! labels matching no hall: %s -- add an alias in "
                                "config/halls.json", ", ".join(result["unplaced_labels"]))
        except Exception as exc:
            log.warning("Specials check failed: %s", exc)

    catalog_path = ROOT / "data" / "dishes.json"
    previous = json.loads(catalog_path.read_text()) if catalog_path.exists() else {}
    # Same code path as scripts/rebuild_catalog.py, so scraping and rebuilding
    # cannot drift apart. After the specials, which are dishes too: a poster
    # fetched tonight has to be in the catalog tonight to queue its pictures.
    catalog = build_catalog(menuslib.recent(ROOT), table, previous, specialslib.dishes(ROOT))
    catalog_path.write_text(json.dumps(catalog, indent=1, ensure_ascii=False, sort_keys=True) + "\n")

    log.info("Scraped %d services / %d dish rows", total_services, total_dishes)
    log.info("%s", summarize_catalog(catalog))

    # Informational: translation is a separate step -- the next one in CI,
    # `make translate` on a laptop. This says how much of today's menu is
    # waiting for it.
    log.info("%s", zhlib.summarize(ROOT))
    untranslated = sum(len(v) for v in zhlib.missing(ROOT).values())
    if untranslated:
        log.info("%d new items to translate -- run: make translate", untranslated)

    # What the source was offering tonight, for scripts/check_source.py to read
    # once the night's data is safely committed. Only written when this run
    # actually looked: a --skip-specials run must not record "no poster linked"
    # and have that read as R&DE having dropped it. A partial scrape is the same
    # argument -- the dropdown was still read in full, so halls are always fair.
    if not specials_checked:
        specials_url = sourcelib.load(ROOT).get("specials_url")
    if not hours_checked:
        hours_error = sourcelib.load(ROOT).get("hours_error")
    sourcelib.record(
        ROOT, halls=scraper.available_halls(),
        window=[d.isoformat() for d in days],
        specials_url=specials_url,
        hours_error=hours_error,
    )

    # Said here too, so a local run shows it. CI is where it has teeth.
    for item in sourcelib.drift(ROOT, config):
        log.warning("!! %s", item)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
