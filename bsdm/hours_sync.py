"""Sync dining hall schedules and holiday closures from R&DE hours sources.

When bsdm/hours.py detects that the R&DE Dining Locations & Hours page or a
linked holiday/break schedule PDF/page has moved, this module asks a language
model (via bsdm/llm.py) to extract structured term rules, special-week hours,
and closure boundaries, validates them strictly in Python, compiles exact
partial-day / closure / late-night entries, and merges them into
config/halls.json without overwriting static metadata, historical entries, or
hand-pinned (`"manual": true`) overrides.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date, timedelta
from pathlib import Path

from bsdm.llm import LLMError, Unavailable, parse_json

MEAL_ORDER = ("Breakfast", "Lunch", "Dinner")
_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d|24:00$")
_BREAK_TOPICS = ("winter", "spring", "thanksgiving", "summer", "nso")

SYSTEM = (
    "You extract Stanford R&DE dining hall operating hours and holiday/break "
    "schedules into one JSON object. Reply with valid JSON and nothing else: "
    "no prose, no markdown explanation."
)


class HoursSyncError(LLMError):
    """Extracted schedule JSON was missing, malformed, or failed validation."""


def _hall_summary(hall: dict) -> str:
    aliases = f", aliases={hall['aliases']}" if hall.get("aliases") else ""
    parts = [f"- id={hall['id']!r}, name={hall['name']!r}, short={hall['short']!r}{aliases}"]
    open_ended = [s for s in hall.get("schedules", []) if s.get("to") is None and not s.get("manual")]
    if open_ended:
        lbl = open_ended[0].get("label", "Current")
        frm = open_ended[0].get("from", "?")
        rules = "; ".join(f"days={s['days']} meals={json.dumps(s['meals'])}" for s in open_ended)
        parts.append(f"  current_term: {lbl!r} (from {frm}): {rules}")
    if ln := hall.get("late_night"):
        parts.append(f"  late_night: name={ln['name']!r}, days={ln['days']}, hours={ln['hours']}")
    return "\n".join(parts)


def _trim_hours_page(text: str) -> str:
    """Trim non-public housing lists and concept essays before sending to the LLM."""
    for marker in ("Suites Dining", "Hours are subject to change"):
        idx = text.find(f"\n{marker}\n")
        if idx != -1:
            return text[:idx]
    return text


def build_prompt(bundle: dict, config: dict, today: date) -> str:
    """Build the extraction prompt from the live R&DE page text and attachments."""
    active_halls = [h for h in config.get("halls", []) if h.get("active")]
    hall_lines = "\n".join(_hall_summary(h) for h in active_halls)

    main_text = _trim_hours_page(bundle.get("text", ""))
    doc_blocks = [f"=== Main R&DE Hours Page ({bundle.get('url', '')}) ===\n{main_text}"]
    for att in bundle.get("attachments", []):
        doc_blocks.append(
            f"=== Linked Document: {att.get('label', '')} ({att.get('url', '')}) ===\n{att.get('text', '')}"
        )
    docs = "\n\n".join(doc_blocks)

    return f"""Today's date: {today.isoformat()} ({today.strftime('%A')})

Known active Stanford dining halls (use ONLY these exact hall ids as keys under "halls"):
{hall_lines}

Ignore non-public dining locations (Suites Dining, Yost/Murray/EAST, Row Self-Op Dining, Co-Op Dining) and ignore retail Cafes/Markets/Tresidder (Axe & Palm, Starbucks, Zaida's Kitchen, Market at Munger, etc.).

Extract the current regular term schedule, any explicit special/holiday week schedules, any break/holiday closures, and any late-night closures for every active dining hall listed above.

Return ONE JSON object with this exact shape:
{{
  "halls": {{
    "<hall_id>": {{
      "term": {{
        "label": "Fall Hours",
        "from": "YYYY-MM-DD" or null,
        "rules": [
          {{"days": [0, 1, 2, 3, 4], "meals": {{"Breakfast": ["07:30", "10:00"], "Lunch": ["11:00", "15:00"], "Dinner": ["17:00", "20:30"]}}}}
        ]
      }},
      "specials": [
        {{
          "from": "YYYY-MM-DD",
          "to": "YYYY-MM-DD",
          "label": "Thanksgiving Week Hours",
          "days": [0, 1, 2, 3, 4],
          "meals": {{"Breakfast": ["07:30", "10:00"], "Lunch": ["11:00", "14:00"], "Dinner": ["17:00", "20:00"]}}
        }}
      ],
      "closures": [
        {{
          "label": "Winter Break",
          "last_service_date": "YYYY-MM-DD" or null,
          "last_meal": "Breakfast" | "Brunch" | "Lunch" | "Dinner" | null,
          "last_meal_end": "HH:MM" or null,
          "reopen_date": "YYYY-MM-DD" or null,
          "reopen_meal": "Breakfast" | "Brunch" | "Lunch" | "Dinner" | null,
          "closed_from": "YYYY-MM-DD" or null,
          "closed_to": "YYYY-MM-DD" or null
        }}
      ],
      "late_night": null or {{
        "days": [1, 2, 3, 4, 5],
        "hours": ["21:00", "02:00"],
        "closed": [
          {{
            "label": "Winter Break",
            "last_service_date": "YYYY-MM-DD" or null,
            "reopen_date": "YYYY-MM-DD" or null,
            "closed_from": "YYYY-MM-DD" or null,
            "closed_to": "YYYY-MM-DD" or null
          }}
        ]
      }}
    }}
  }}
}}

Rules:
1. "days" uses integers 0=Mon, 1=Tue, 2=Wed, 3=Thu, 4=Fri, 5=Sat, 6=Sun.
2. In "term.rules" and "specials.meals", weekend "Brunch/Lunch" MUST use meal key "Lunch" (never "Brunch"). Only use keys "Breakfast", "Lunch", "Dinner" with 24-hour ["HH:MM", "HH:MM"] times.
3. For "term.from": output an ISO date ONLY if the page explicitly gives a start/effective date (e.g., "Winter Hours Begin January 2" -> "2027-01-02"); otherwise null.
4. Resolve month/day dates that omit a year using Today's date and document titles/URLs (e.g. near 2026-12-06, "December 9" is "2026-12-09" and "January 2" is "2027-01-02").
5. For break/holiday closures phrased as closing after a meal/service and reopening on a date:
   - Set "last_service_date", "last_meal" (use null if it just says "after service"), "last_meal_end" (e.g. "13:30" for "After Lunch (1:30 pm)", else null), "reopen_date", and "reopen_meal" (e.g. "Brunch", "Lunch", "Breakfast", "Dinner", or null). Leave "closed_from" and "closed_to" as null.
   - Only use "closed_from" and "closed_to" when an announcement gives closed dates directly without last-service/reopen wording (e.g., "Closed Jan 18").
   - Always include the break/holiday name in "label" (e.g., "Winter Break", "Thanksgiving", "Spring Break").
6. For "late_night": set to null for halls without a late-night service. Note "Arrillaga Nights" belongs to "arrillaga" and "Late Night at Lakeside" (or "Lake Night @ Lakeside") belongs to "lakeside". "days" are the weekdays the late-night service opens on (e.g., "Tuesday - Saturday" -> [1,2,3,4,5], "Sunday - Thursday" -> [6,0,1,2,3]).

Source documents:
{docs}"""


def _norm_meal(name: str | None, *, allow_brunch: bool = False) -> str | None:
    if name is None:
        return None
    low = str(name).strip().lower()
    if not low or low in ("all", "service", "none"):
        return None
    if low == "breakfast":
        return "Breakfast"
    if low in ("lunch", "brunch", "brunch/lunch"):
        return "Brunch" if (allow_brunch and low == "brunch") else "Lunch"
    if low == "dinner":
        return "Dinner"
    raise HoursSyncError(f"unsupported meal name {name!r}")


def _check_date(value: object, today: date, field: str) -> str:
    if not isinstance(value, str):
        raise HoursSyncError(f"{field}: expected ISO date string, got {value!r}")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise HoursSyncError(f"{field}: invalid ISO date {value!r}") from exc
    if abs((parsed - today).days) > 400:
        raise HoursSyncError(f"{field}: date {value!r} is implausibly far from {today.isoformat()}")
    return parsed.isoformat()


def _check_time(value: object, field: str) -> str:
    if not isinstance(value, str) or not _TIME_RE.fullmatch(value.strip()):
        raise HoursSyncError(f"{field}: invalid 24h HH:MM time {value!r}")
    return value.strip()


def _check_days(value: object, field: str) -> list[int]:
    if not isinstance(value, list) or not value:
        raise HoursSyncError(f"{field}: days must be a non-empty list, got {value!r}")
    out = []
    for d in value:
        if not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6:
            raise HoursSyncError(f"{field}: invalid weekday {d!r}")
        if d not in out:
            out.append(d)
    return out


def _check_meals(value: object, field: str) -> dict[str, list[str]]:
    if not isinstance(value, dict) or not value:
        raise HoursSyncError(f"{field}: meals must be a non-empty object")
    out: dict[str, list[str]] = {}
    for k, span in value.items():
        meal = _norm_meal(k)
        if meal not in MEAL_ORDER:
            raise HoursSyncError(f"{field}: unexpected meal {k!r}")
        if not isinstance(span, list) or len(span) != 2:
            raise HoursSyncError(f"{field}.{meal}: expected [open, close], got {span!r}")
        t_open = _check_time(span[0], f"{field}.{meal}[0]")
        t_close = _check_time(span[1], f"{field}.{meal}[1]")
        if t_open >= t_close:
            raise HoursSyncError(f"{field}.{meal}: open {t_open} must precede close {t_close}")
        out[meal] = [t_open, t_close]
    # Keep canonical meal order
    return {m: out[m] for m in MEAL_ORDER if m in out}


def validate_extraction(raw: dict, config: dict, today: date, bundle_text: str = "") -> dict:
    """Validate and normalize the LLM's extracted schedule dictionary."""
    if not isinstance(raw, dict) or not isinstance(raw.get("halls"), dict):
        raise HoursSyncError("response must contain a 'halls' object")

    active_by_id = {h["id"]: h for h in config.get("halls", []) if h.get("active")}
    halls_in = raw["halls"]
    if not halls_in:
        raise HoursSyncError("extracted 'halls' object is empty")

    unknown = sorted(set(halls_in) - set(active_by_id))
    if unknown:
        raise HoursSyncError(f"unknown or inactive hall id(s): {', '.join(unknown)}")

    # Ensure every active hall mentioned on the page is included so a truncated reply fails.
    low_text = bundle_text.lower()
    if low_text:
        expected_ids = {
            hid for hid, h in active_by_id.items()
            if h["name"].lower() in low_text or h["short"].lower() in low_text
        }
        missing = sorted(expected_ids - set(halls_in))
        if missing:
            raise HoursSyncError(f"missing active hall(s) from extraction: {', '.join(missing)}")

    normalized: dict[str, dict] = {}
    for hid, item in halls_in.items():
        if not isinstance(item, dict):
            raise HoursSyncError(f"{hid}: hall entry must be an object")
        term = item.get("term")
        if not isinstance(term, dict) or not isinstance(term.get("label"), str) or not term["label"].strip():
            raise HoursSyncError(f"{hid}.term: missing label")
        term_from = _check_date(term["from"], today, f"{hid}.term.from") if term.get("from") is not None else None
        raw_rules = term.get("rules")
        if not isinstance(raw_rules, list) or not raw_rules:
            raise HoursSyncError(f"{hid}.term.rules: must be a non-empty list")
        rules = [
            {
                "days": _check_days(r.get("days"), f"{hid}.term.rules[{i}].days"),
                "meals": _check_meals(r.get("meals"), f"{hid}.term.rules[{i}].meals"),
            }
            for i, r in enumerate(raw_rules)
        ]

        specials = []
        for i, sp in enumerate(item.get("specials") or []):
            if not isinstance(sp, dict):
                raise HoursSyncError(f"{hid}.specials[{i}]: must be an object")
            lbl = str(sp.get("label") or "").strip()
            if not lbl:
                raise HoursSyncError(f"{hid}.specials[{i}].label: missing")
            s_from = _check_date(sp.get("from"), today, f"{hid}.specials[{i}].from")
            s_to = _check_date(sp.get("to"), today, f"{hid}.specials[{i}].to")
            if s_from > s_to or (date.fromisoformat(s_to) - date.fromisoformat(s_from)).days > 90:
                raise HoursSyncError(f"{hid}.specials[{i}]: invalid range {s_from}..{s_to}")
            specials.append({
                "from": s_from,
                "to": s_to,
                "label": lbl,
                "days": _check_days(sp.get("days"), f"{hid}.specials[{i}].days"),
                "meals": _check_meals(sp.get("meals"), f"{hid}.specials[{i}].meals"),
            })

        closures = []
        for i, cl in enumerate(item.get("closures") or []):
            closures.append(_validate_closure(cl, today, f"{hid}.closures[{i}]"))

        ln_cfg = active_by_id[hid].get("late_night")
        ln_in = item.get("late_night")
        late_night = None
        if ln_cfg and ln_in is not None:
            if not isinstance(ln_in, dict):
                raise HoursSyncError(f"{hid}.late_night: must be an object or null")
            ln_days = _check_days(ln_in.get("days"), f"{hid}.late_night.days")
            raw_hours = ln_in.get("hours")
            if not isinstance(raw_hours, list) or len(raw_hours) != 2:
                raise HoursSyncError(f"{hid}.late_night.hours: expected [open, close]")
            ln_hours = [
                _check_time(raw_hours[0], f"{hid}.late_night.hours[0]"),
                _check_time(raw_hours[1], f"{hid}.late_night.hours[1]"),
            ]
            ln_closed = [
                _validate_closure(lc, today, f"{hid}.late_night.closed[{i}]", is_late_night=True)
                for i, lc in enumerate(ln_in.get("closed") or [])
            ]
            late_night = {"days": ln_days, "hours": ln_hours, "closed": ln_closed}

        normalized[hid] = {
            "term": {"label": term["label"].strip(), "from": term_from, "rules": rules},
            "specials": specials,
            "closures": closures,
            "late_night": late_night,
        }

    return normalized


def _validate_closure(cl: object, today: date, field: str, *, is_late_night: bool = False) -> dict:
    if not isinstance(cl, dict):
        raise HoursSyncError(f"{field}: must be an object")
    lbl = str(cl.get("label") or "").strip()
    if not lbl:
        raise HoursSyncError(f"{field}.label: missing")

    if cl.get("last_service_date") is not None or cl.get("reopen_date") is not None:
        if cl.get("last_service_date") is None or cl.get("reopen_date") is None:
            raise HoursSyncError(f"{field}: last_service_date and reopen_date must both be set")
        c_iso = _check_date(cl["last_service_date"], today, f"{field}.last_service_date")
        r_iso = _check_date(cl["reopen_date"], today, f"{field}.reopen_date")
        c_d, r_d = date.fromisoformat(c_iso), date.fromisoformat(r_iso)
        if c_d >= r_d or (r_d - c_d).days > 90:
            raise HoursSyncError(f"{field}: invalid closure span {c_iso} -> {r_iso}")
        if is_late_night:
            return {"label": lbl, "last_service_date": c_iso, "reopen_date": r_iso}
        last_meal = _norm_meal(cl.get("last_meal"))
        reopen_meal = _norm_meal(cl.get("reopen_meal"))
        last_end = _check_time(cl["last_meal_end"], f"{field}.last_meal_end") if cl.get("last_meal_end") else None
        return {
            "label": lbl,
            "last_service_date": c_iso,
            "last_meal": last_meal,
            "last_meal_end": last_end,
            "reopen_date": r_iso,
            "reopen_meal": reopen_meal,
        }

    if cl.get("closed_from") is not None or cl.get("closed_to") is not None:
        if cl.get("closed_from") is None or cl.get("closed_to") is None:
            raise HoursSyncError(f"{field}: closed_from and closed_to must both be set")
        c_from = _check_date(cl["closed_from"], today, f"{field}.closed_from")
        c_to = _check_date(cl["closed_to"], today, f"{field}.closed_to")
        if c_from > c_to or (date.fromisoformat(c_to) - date.fromisoformat(c_from)).days > 90:
            raise HoursSyncError(f"{field}: invalid closed span {c_from}..{c_to}")
        return {"label": lbl, "closed_from": c_from, "closed_to": c_to}

    raise HoursSyncError(f"{field}: must provide last_service_date/reopen_date or closed_from/closed_to")


def _rules_signature(entries: list[dict]) -> list[tuple]:
    return sorted(
        (
            tuple(sorted(e.get("days", []))),
            tuple(sorted((m, tuple(span)) for m, span in e.get("meals", {}).items())),
        )
        for e in entries
    )


def _break_topic(label: str) -> str | None:
    low = label.lower()
    for topic in _BREAK_TOPICS:
        if topic in low:
            return topic
    return None


def _overlaps(a: dict, b: dict) -> bool:
    a_to = a.get("to") or "9999-12-31"
    b_to = b.get("to") or "9999-12-31"
    return a["from"] <= b_to and b["from"] <= a_to


def _schedule_semantics(entry: dict) -> tuple:
    return (
        entry["from"],
        entry.get("to"),
        tuple(sorted(entry.get("days", []))),
        tuple(sorted((m, tuple(span)) for m, span in entry.get("meals", {}).items())),
    )


def _closed_semantics(entry: dict) -> tuple:
    return (entry["from"], entry["to"])


def _merge_hall(existing_hall: dict, extracted: dict, today: date) -> dict:
    """Compile extracted schedules/closures and merge safely into one hall dict."""
    today_iso = today.isoformat()
    hall = copy.deepcopy(existing_hall)
    existing = hall.get("schedules", [])

    pinned = [dict(s) for s in existing if s.get("manual")]
    past = [dict(s) for s in existing if not s.get("manual") and s.get("to") is not None and s["to"] < today_iso]
    existing_open = [dict(s) for s in existing if not s.get("manual") and s.get("to") is None]
    existing_future = [
        dict(s) for s in existing
        if not s.get("manual") and s.get("to") is not None and s["to"] >= today_iso
    ]

    # 1. Term schedule compilation (preserving historical terms by capping `to`)
    term = extracted["term"]
    term_rules = term["rules"]
    if (
        existing_open
        and _rules_signature(existing_open) == _rules_signature(term_rules)
        and (term["from"] is None or term["from"] == existing_open[0]["from"])
        and existing_open[0].get("label", "").lower() == term["label"].lower()
    ):
        compiled_term = existing_open
        capped_old_term: list[dict] = []
    else:
        new_from = term["from"]
        if new_from is None:
            if existing_open and existing_open[0].get("label", "").lower() == term["label"].lower():
                new_from = existing_open[0]["from"]
            else:
                new_from = today_iso
        compiled_term = [
            {
                "from": new_from,
                "to": None,
                "label": term["label"],
                "days": list(r["days"]),
                "meals": dict(r["meals"]),
                "source": "auto",
            }
            for r in term_rules
        ]
        capped_old_term = []
        if existing_open and existing_open[0]["from"] < new_from:
            cap_to = (date.fromisoformat(new_from) - timedelta(days=1)).isoformat()
            for s in existing_open:
                if s["from"] <= cap_to:
                    capped = dict(s)
                    capped["to"] = cap_to
                    capped_old_term.append(capped)

    # 2. Special schedules
    compiled_specials = [
        {
            "from": sp["from"],
            "to": sp["to"],
            "label": sp["label"],
            "days": list(sp["days"]),
            "meals": dict(sp["meals"]),
            "source": "auto",
        }
        for sp in extracted.get("specials", [])
    ]

    def lookup_base_meals(day: date) -> dict[str, list[str]]:
        iso = day.isoformat()
        wd = day.weekday()
        for table in (compiled_specials, compiled_term, capped_old_term, existing_open):
            for sched in table:
                if sched["from"] > iso:
                    continue
                if sched.get("to") and sched["to"] < iso:
                    continue
                if wd in sched.get("days", []):
                    return dict(sched.get("meals", {}))
        return {}

    # 3. Closure compilation (including partial boundary days)
    compiled_closures: list[dict] = []
    for cl in extracted.get("closures", []):
        if "closed_from" in cl:
            compiled_closures.append({
                "from": cl["closed_from"],
                "to": cl["closed_to"],
                "label": f"{cl['label']} closure",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "meals": {},
                "source": "auto",
            })
            continue

        c_date = date.fromisoformat(cl["last_service_date"])
        r_date = date.fromisoformat(cl["reopen_date"])
        lbl = cl["label"]

        base_close = lookup_base_meals(c_date)
        last_meal = cl.get("last_meal")
        last_end = cl.get("last_meal_end")
        if base_close and last_meal and last_meal in base_close:
            cutoff_idx = MEAL_ORDER.index(last_meal)
            kept = {
                m: list(base_close[m])
                for m in MEAL_ORDER
                if m in base_close and MEAL_ORDER.index(m) <= cutoff_idx
            }
            if last_end and kept[last_meal][0] < last_end:
                kept[last_meal][1] = last_end
            if kept != base_close:
                meal_desc = "brunch" if (last_meal == "Lunch" and c_date.weekday() >= 5) else last_meal.lower()
                end_note = f" ({last_end})" if last_end else ""
                compiled_closures.append({
                    "from": c_date.isoformat(),
                    "to": c_date.isoformat(),
                    "label": f"{lbl}: closes after {meal_desc}{end_note} {c_date.strftime('%b %-d')}",
                    "days": [0, 1, 2, 3, 4, 5, 6],
                    "meals": kept,
                    "source": "auto",
                })

        full_start = c_date + timedelta(days=1)
        full_end = r_date - timedelta(days=1)
        if full_start <= full_end:
            close_phrase = f"after {last_meal.lower()} " if last_meal else "after service "
            reopen_meal = cl.get("reopen_meal")
            reopen_phrase = f"reopens with {reopen_meal.lower()} " if reopen_meal else "reopens "
            compiled_closures.append({
                "from": full_start.isoformat(),
                "to": full_end.isoformat(),
                "label": f"{lbl} closure: {close_phrase}{c_date.strftime('%b %-d')}, {reopen_phrase}{r_date.strftime('%b %-d')}",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "meals": {},
                "source": "auto",
            })

        reopen_base = lookup_base_meals(r_date)
        reopen_meal = cl.get("reopen_meal")
        if reopen_base and reopen_meal and reopen_meal in reopen_base:
            start_idx = MEAL_ORDER.index(reopen_meal)
            kept_reopen = {
                m: list(reopen_base[m])
                for m in MEAL_ORDER
                if m in reopen_base and MEAL_ORDER.index(m) >= start_idx
            }
            if kept_reopen != reopen_base:
                meal_desc = "brunch" if (reopen_meal == "Lunch" and r_date.weekday() >= 5) else reopen_meal.lower()
                compiled_closures.append({
                    "from": r_date.isoformat(),
                    "to": r_date.isoformat(),
                    "label": f"{lbl}: reopens with {meal_desc} {r_date.strftime('%b %-d')}",
                    "days": [0, 1, 2, 3, 4, 5, 6],
                    "meals": kept_reopen,
                    "source": "auto",
                })

    # 4. Merge exceptions with existing past & unpinned future records
    compiled_exceptions = compiled_closures + compiled_specials
    past_sigs = {_schedule_semantics(s) for s in past}
    active_compiled = [
        e for e in compiled_exceptions
        if e["to"] >= today_iso and _schedule_semantics(e) not in past_sigs
    ]

    preserved_future = []
    for old in existing_future:
        if old.get("source") == "auto":
            continue
        old_topic = _break_topic(old.get("label", ""))
        superseded = any(
            _overlaps(old, new) or (old_topic and old_topic == _break_topic(new.get("label", "")))
            for new in active_compiled
        )
        if not superseded:
            preserved_future.append(old)

    def span_key(s: dict) -> tuple:
        span = (date.fromisoformat(s["to"]) - date.fromisoformat(s["from"])).days
        return (span, 0 if s.get("meals") == {} else 1, s["from"])

    bounded_current = sorted(active_compiled + preserved_future, key=span_key)
    bounded_past = sorted(past, key=span_key)
    hall["schedules"] = (
        pinned
        + bounded_current
        + bounded_past
        + compiled_term
        + capped_old_term
    )

    # 5. Late-night schedule and closures
    if hall.get("late_night") and extracted.get("late_night") and not hall["late_night"].get("manual"):
        ln = dict(hall["late_night"])
        ext_ln = extracted["late_night"]
        ln["days"] = list(ext_ln["days"])
        ln["hours"] = list(ext_ln["hours"])

        old_closed = ln.get("closed", [])
        ln_pinned = [dict(c) for c in old_closed if c.get("manual")]
        ln_past = [dict(c) for c in old_closed if not c.get("manual") and c["to"] < today_iso]
        ln_future = [dict(c) for c in old_closed if not c.get("manual") and c["to"] >= today_iso]

        compiled_ln_closed = []
        for lc in ext_ln.get("closed", []):
            if "closed_from" in lc:
                c_from, c_to = lc["closed_from"], lc["closed_to"]
                c_lbl = lc["label"]
            else:
                c_d = date.fromisoformat(lc["last_service_date"])
                r_d = date.fromisoformat(lc["reopen_date"])
                c_from = (c_d + timedelta(days=1)).isoformat()
                c_to = (r_d - timedelta(days=1)).isoformat()
                c_lbl = f"{lc['label']}: closes after service {c_d.strftime('%b %-d')}, reopens {r_d.strftime('%b %-d')}"
            if c_from <= c_to:
                compiled_ln_closed.append({"from": c_from, "to": c_to, "label": c_lbl, "source": "auto"})

        ln_past_sigs = {_closed_semantics(c) for c in ln_past}
        active_ln_closed = [
            c for c in compiled_ln_closed
            if c["to"] >= today_iso and _closed_semantics(c) not in ln_past_sigs
        ]
        ln_preserved = []
        for old in ln_future:
            if old.get("source") == "auto":
                continue
            old_topic = _break_topic(old.get("label", ""))
            superseded = any(
                _overlaps(old, new) or (old_topic and old_topic == _break_topic(new.get("label", "")))
                for new in active_ln_closed
            )
            if not superseded:
                ln_preserved.append(old)

        ln["closed"] = sorted(
            ln_pinned + ln_past + active_ln_closed + ln_preserved,
            key=lambda c: (c["from"], c["to"]),
        )
        hall["late_night"] = ln

    return hall


def _effective_samples(schedules: list[dict]) -> list[tuple[str, dict[str, list[str]]]]:
    """Sample effective meals for every boundary date covered by bounded schedules."""
    dates = set()
    for s in schedules:
        if s.get("to") is None:
            continue
        f = date.fromisoformat(s["from"])
        t = date.fromisoformat(s["to"])
        for d in (f, t):
            dates.add(d)
        # Also sample every day inside shorter bounded exceptions (<= 90 days)
        if (t - f).days <= 90:
            cur = f
            while cur <= t:
                dates.add(cur)
                cur += timedelta(days=1)

    out = []
    for d in sorted(dates):
        iso = d.isoformat()
        wd = d.weekday()
        meals = {}
        for s in schedules:
            if s["from"] > iso:
                continue
            if s.get("to") and s["to"] < iso:
                continue
            if wd in s.get("days", []):
                meals = {m: list(v) for m, v in sorted(s.get("meals", {}).items())}
                break
        out.append((iso, meals))
    return out


def _semantic_hall_state(hall: dict) -> dict:
    """Schedule + late_night semantics ignoring metadata tags and non-overlapping order."""
    schedules = sorted(
        (
            {
                "from": s["from"],
                "to": s.get("to"),
                "days": sorted(s.get("days", [])),
                "meals": {m: list(v) for m, v in sorted(s.get("meals", {}).items())},
            }
            for s in hall.get("schedules", [])
        ),
        key=lambda s: (s["from"], s["to"] or "9999-12-31", s["days"]),
    )
    return {
        "schedules": schedules,
        "effective": _effective_samples(hall.get("schedules", [])),
        "late_night": (
            {
                "days": list(hall["late_night"]["days"]),
                "hours": list(hall["late_night"]["hours"]),
                "closed": [
                    {"from": c["from"], "to": c["to"]}
                    for c in hall["late_night"].get("closed", [])
                ],
            }
            if hall.get("late_night")
            else None
        ),
    }


def extract(bundle: dict, config: dict, llm, today: date) -> dict:
    """Ask `llm` for structured schedules and validate strictly.

    When `llm` is a Chain, tries each available backend in order so a single
    timed-out or garbled model falls through to the next rather than failing the run.
    """
    prompt = build_prompt(bundle, config, today)
    bundle_text = bundle.get("text", "") + "\n" + "\n".join(
        a.get("text", "") for a in bundle.get("attachments", [])
    )

    backends = list(getattr(llm, "backends", (llm,)))
    saw_error: Exception | None = None
    saw_unavailable: Unavailable | None = None

    for backend in backends:
        if hasattr(backend, "available") and not backend.available():
            continue
        attempts = 1 if len(backends) > 1 else 2
        for _ in range(attempts):
            try:
                answer = backend.ask(prompt, system=SYSTEM)
                parsed = parse_json(answer)
                return validate_extraction(parsed, config, today, bundle_text=bundle_text)
            except Unavailable as exc:
                saw_unavailable = exc
                break
            except LLMError as exc:
                saw_error = exc

    if saw_error is not None:
        raise HoursSyncError(str(saw_error))
    raise saw_unavailable or Unavailable("LLM backend unavailable")


def sync(
    root: Path,
    bundle: dict,
    llm,
    *,
    today: date | None = None,
    dry_run: bool = False,
) -> dict:
    """Parse `bundle`, merge into config/halls.json if semantically changed, and report."""
    from bsdm.menus import today as pacific_today

    day = today or pacific_today()
    config_path = root / "config" / "halls.json"
    config = json.loads(config_path.read_text())

    extracted = extract(bundle, config, llm, day)

    updated = copy.deepcopy(config)
    changed_halls: list[str] = []
    for idx, hall in enumerate(updated.get("halls", [])):
        if not hall.get("active") or hall["id"] not in extracted:
            continue
        merged = _merge_hall(hall, extracted[hall["id"]], day)
        if _semantic_hall_state(merged) != _semantic_hall_state(hall):
            changed_halls.append(hall["id"])
        updated["halls"][idx] = merged

    if changed_halls and not dry_run:
        updated["_captured"] = day.isoformat()
        config_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n")

    return {
        "changed_halls": changed_halls,
        "updated_config": updated,
        "extracted": extracted,
    }
