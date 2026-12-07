"""LLM extraction, validation, deterministic compilation, and config/halls.json merging."""

from __future__ import annotations

import json
from datetime import date

import pytest

from bsdm import build as buildlib
from bsdm import hours_sync
from bsdm.llm import LLMError, Unavailable


class ScriptedLLM:
    def __init__(self, *answers, available: bool = True):
        self.answers = list(answers)
        self._available = available
        self.prompts: list[str] = []

    @property
    def name(self) -> str:
        return "scripted"

    def available(self) -> bool:
        return self._available

    def ask(self, prompt: str, images=(), system: str = "") -> str:
        self.prompts.append(prompt)
        reply = self.answers.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _bundle(text: str = "DINING LOCATIONS & HOURS\nArrillaga Family Dining Commons\nFall Hours", attachments=()):
    return {
        "sha256": "deadbeef",
        "url": "https://rde.stanford.edu/dining-hospitality/dining-locations-hours",
        "text": text,
        "attachments": list(attachments),
    }


def _arrillaga_project(project):
    project.set_today("2026-12-06")
    project.add_hall(
        "arrillaga",
        name="Arrillaga Family Dining Commons",
        short="Arrillaga",
        aliases=["AFDC"],
        schedules=[
            {
                "from": "2026-09-15",
                "to": "2026-09-15",
                "label": "NSO Hours",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "meals": {"Lunch": ["11:00", "14:30"], "Dinner": ["17:00", "20:00"]},
            },
            {
                "from": "2026-09-18",
                "to": None,
                "label": "Fall Hours",
                "days": [0, 1, 2, 3, 4],
                "meals": {
                    "Breakfast": ["07:30", "10:00"],
                    "Lunch": ["11:00", "15:00"],
                    "Dinner": ["17:00", "20:30"],
                },
            },
            {
                "from": "2026-09-18",
                "to": None,
                "label": "Fall Hours",
                "days": [5, 6],
                "meals": {"Lunch": ["09:30", "13:30"], "Dinner": ["17:00", "20:00"]},
            },
        ],
    )
    project.halls[0]["late_night"] = {
        "name": "Arrillaga Nights",
        "days": [1, 2, 3, 4, 5],
        "hours": ["21:00", "02:00"],
        "closed": [
            {"from": "2026-11-20", "to": "2026-11-30", "label": "Thanksgiving"},
        ],
    }
    project.halls[0]["accent"] = "#CCCCFF"
    project.halls[0]["mark"] = "#B8B8EA"
    project.save_config()
    return project


def _arrillaga_payload(**overrides):
    base = {
        "term": {
            "label": "Fall Hours",
            "from": None,
            "rules": [
                {
                    "days": [0, 1, 2, 3, 4],
                    "meals": {
                        "Breakfast": ["07:30", "10:00"],
                        "Lunch": ["11:00", "15:00"],
                        "Dinner": ["17:00", "20:30"],
                    },
                },
                {
                    "days": [5, 6],
                    "meals": {"Lunch": ["09:30", "13:30"], "Dinner": ["17:00", "20:00"]},
                },
            ],
        },
        "specials": [],
        "closures": [],
        "late_night": {
            "days": [1, 2, 3, 4, 5],
            "hours": ["21:00", "02:00"],
            "closed": [],
        },
    }
    base.update(overrides)
    return {"halls": {"arrillaga": base}}


class TestCompileAndMerge:
    def test_partial_closing_day_and_winter_break_closure_match_ground_truth(self, project):
        _arrillaga_project(project)
        payload = _arrillaga_payload(
            closures=[
                {
                    "label": "Winter Break",
                    "last_service_date": "2026-12-09",
                    "last_meal": "Lunch",
                    "last_meal_end": "13:30",
                    "reopen_date": "2027-01-02",
                    "reopen_meal": "Brunch",
                }
            ],
            late_night={
                "days": [1, 2, 3, 4, 5],
                "hours": ["21:00", "02:00"],
                "closed": [
                    {
                        "label": "Winter Break",
                        "last_service_date": "2026-12-08",
                        "reopen_date": "2027-01-05",
                    }
                ],
            },
        )
        llm = ScriptedLLM(json.dumps(payload))
        res = hours_sync.sync(project.root, _bundle(), llm, today=date(2026, 12, 6))
        assert res["changed_halls"] == ["arrillaga"]

        hall = project.config["halls"][0]
        # Static metadata and historical entries are preserved.
        assert hall["aliases"] == ["AFDC"]
        assert hall["accent"] == "#CCCCFF"
        assert hall["mark"] == "#B8B8EA"
        assert hall["late_night"]["name"] == "Arrillaga Nights"
        assert any(s["from"] == "2026-09-15" for s in hall["schedules"])

        # Dec 9 is Wednesday: Breakfast + shortened Lunch (13:30), no Dinner, no Late Night.
        assert buildlib.schedule_for(hall, date(2026, 12, 9)) == {
            "Breakfast": ["07:30", "10:00"],
            "Lunch": ["11:00", "13:30"],
        }
        # Dec 8 still runs Late Night; Dec 9..Jan 4 does not; Jan 5 (Tuesday) reopens.
        assert "Late Night" in buildlib.schedule_for(hall, date(2026, 12, 8))
        assert buildlib.schedule_for(hall, date(2026, 12, 10)) == {}
        assert buildlib.schedule_for(hall, date(2027, 1, 1)) == {}
        assert buildlib.schedule_for(hall, date(2027, 1, 2)) == {
            "Lunch": ["09:30", "13:30"],
            "Dinner": ["17:00", "20:00"],
        }
        assert "Late Night" in buildlib.schedule_for(hall, date(2027, 1, 5))

        # Closure kind & reopen date work with buildlib._closure_info.
        assert buildlib._closure_info([hall], date(2026, 12, 13)) == {
            "kind": "winter",
            "reopens": "2027-01-02",
        }
        # Historical late-night closure preserved next to Winter Break.
        assert len(hall["late_night"]["closed"]) == 2

    def test_weekend_after_brunch_closing_keeps_brunch_as_lunch_and_drops_dinner(self, project):
        _arrillaga_project(project)
        payload = _arrillaga_payload(
            closures=[
                {
                    "label": "Winter Break",
                    "last_service_date": "2026-12-12",  # Saturday
                    "last_meal": "Brunch",
                    "last_meal_end": None,
                    "reopen_date": "2027-01-02",
                    "reopen_meal": "Brunch",
                }
            ],
            late_night={
                "days": [1, 2, 3, 4, 5],
                "hours": ["21:00", "02:00"],
                "closed": [
                    {"label": "Winter Break", "closed_from": "2026-12-12", "closed_to": "2027-01-04"}
                ],
            },
        )
        hours_sync.sync(project.root, _bundle(), ScriptedLLM(json.dumps(payload)), today=date(2026, 12, 6))
        hall = project.config["halls"][0]
        assert buildlib.schedule_for(hall, date(2026, 12, 12)) == {"Lunch": ["09:30", "13:30"]}
        assert buildlib.schedule_for(hall, date(2026, 12, 13)) == {}
        assert buildlib.schedule_for(hall, date(2027, 1, 2)) == {
            "Lunch": ["09:30", "13:30"],
            "Dinner": ["17:00", "20:00"],
        }

    def test_partial_reopening_day_drops_earlier_meals(self, project):
        _arrillaga_project(project)
        payload = _arrillaga_payload(
            closures=[
                {
                    "label": "Winter Break",
                    "last_service_date": "2026-12-11",  # Friday (after Dinner)
                    "last_meal": "Dinner",
                    "last_meal_end": None,
                    "reopen_date": "2027-01-04",  # Monday
                    "reopen_meal": "Dinner",
                }
            ],
        )
        hours_sync.sync(project.root, _bundle(), ScriptedLLM(json.dumps(payload)), today=date(2026, 12, 6))
        hall = project.config["halls"][0]
        # Friday Dec 11 keeps full normal weekday meals (no redundant partial day)
        assert buildlib.schedule_for(hall, date(2026, 12, 11)) == {
            "Breakfast": ["07:30", "10:00"],
            "Lunch": ["11:00", "15:00"],
            "Dinner": ["17:00", "20:30"],
            "Late Night": ["21:00", "02:00"],
        }
        assert buildlib.schedule_for(hall, date(2027, 1, 3)) == {}
        assert buildlib.schedule_for(hall, date(2027, 1, 4)) == {"Dinner": ["17:00", "20:30"]}
        assert buildlib.schedule_for(hall, date(2027, 1, 5))["Breakfast"] == ["07:30", "10:00"]

    def test_explicit_closed_from_to_and_term_transition_caps_old_term(self, project):
        _arrillaga_project(project)
        payload = _arrillaga_payload(
            term={
                "label": "Winter Hours",
                "from": "2027-01-02",
                "rules": [
                    {
                        "days": [0, 1, 2, 3, 4],
                        "meals": {
                            "Breakfast": ["08:00", "10:00"],
                            "Lunch": ["11:00", "14:30"],
                            "Dinner": ["17:00", "20:30"],
                        },
                    },
                    {
                        "days": [5, 6],
                        "meals": {"Lunch": ["10:00", "13:30"], "Dinner": ["17:00", "20:00"]},
                    },
                ],
            },
            closures=[
                {"label": "MLK Day", "closed_from": "2027-01-18", "closed_to": "2027-01-18"}
            ],
        )
        hours_sync.sync(project.root, _bundle(), ScriptedLLM(json.dumps(payload)), today=date(2026, 12, 20))
        hall = project.config["halls"][0]
        # Dec 21 still uses capped Fall Hours, not Winter Hours
        assert buildlib.schedule_for(hall, date(2026, 12, 21))["Breakfast"] == ["07:30", "10:00"]
        # Jan 4 uses Winter Hours
        assert buildlib.schedule_for(hall, date(2027, 1, 4))["Breakfast"] == ["08:00", "10:00"]
        # Jan 18 (MLK Day) is closed even though Winter Hours started Jan 2
        assert buildlib.schedule_for(hall, date(2027, 1, 18)) == {}

    def test_manual_pin_is_never_overwritten_and_unpinned_break_updates(self, project):
        _arrillaga_project(project)
        project.halls[0]["schedules"].insert(
            0,
            {
                "from": "2026-12-25",
                "to": "2026-12-25",
                "label": "Manual override",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "meals": {"Dinner": ["17:00", "19:00"]},
                "manual": True,
            },
        )
        project.halls[0]["schedules"].insert(
            1,
            {
                "from": "2026-12-10",
                "to": "2027-01-01",
                "label": "Winter Break closure",
                "days": [0, 1, 2, 3, 4, 5, 6],
                "meals": {},
            },
        )
        project.save_config()

        # Updated PDF extends Winter Break through Jan 2 (reopens Jan 3).
        payload = _arrillaga_payload(
            closures=[
                {
                    "label": "Winter Break",
                    "last_service_date": "2026-12-09",
                    "last_meal": "Dinner",
                    "last_meal_end": None,
                    "reopen_date": "2027-01-03",
                    "reopen_meal": "Brunch",
                }
            ],
            late_night={
                "days": [1, 2, 3, 4, 5],
                "hours": ["21:00", "02:00"],
                "closed": [
                    {"label": "Winter Break", "closed_from": "2026-12-10", "closed_to": "2027-01-04"}
                ],
            },
        )
        hours_sync.sync(project.root, _bundle(), ScriptedLLM(json.dumps(payload)), today=date(2026, 12, 6))
        hall = project.config["halls"][0]
        # Manual Dec 25 pin stays active over the updated Winter Break closure.
        assert buildlib.schedule_for(hall, date(2026, 12, 25)) == {"Dinner": ["17:00", "19:00"]}
        # Unpinned Winter Break closure updated from Jan 1 -> Jan 2.
        assert buildlib.schedule_for(hall, date(2027, 1, 2)) == {}
        assert buildlib.schedule_for(hall, date(2027, 1, 3))["Lunch"] == ["09:30", "13:30"]

    def test_dry_run_does_not_write_files(self, project):
        _arrillaga_project(project)
        before = (project.root / "config" / "halls.json").read_text()
        payload = _arrillaga_payload(
            closures=[{"label": "Winter Break", "closed_from": "2026-12-20", "closed_to": "2026-12-21"}]
        )
        res = hours_sync.sync(
            project.root, _bundle(), ScriptedLLM(json.dumps(payload)),
            today=date(2026, 12, 6), dry_run=True,
        )
        assert res["changed_halls"] == ["arrillaga"]
        assert (project.root / "config" / "halls.json").read_text() == before


class TestValidationAndErrors:
    def test_rejects_wrong_year_where_reopen_precedes_close(self, project):
        _arrillaga_project(project)
        bad = _arrillaga_payload(
            closures=[
                {
                    "label": "Winter Break",
                    "last_service_date": "2026-12-09",
                    "last_meal": "Lunch",
                    "last_meal_end": "13:30",
                    "reopen_date": "2026-01-02",
                    "reopen_meal": "Brunch",
                }
            ]
        )
        llm = ScriptedLLM(json.dumps(bad), json.dumps(bad))
        with pytest.raises(hours_sync.HoursSyncError, match="invalid closure span"):
            hours_sync.sync(project.root, _bundle(), llm, today=date(2026, 12, 6))

    def test_rejects_missing_hall_that_appears_on_page(self, project):
        _arrillaga_project(project)
        project.add_hall("wilbur", name="Wilbur Dining", short="Wilbur")
        llm = ScriptedLLM(json.dumps(_arrillaga_payload()), json.dumps(_arrillaga_payload()))
        bundle = _bundle("Arrillaga Family Dining Commons\nWilbur Dining")
        with pytest.raises(hours_sync.HoursSyncError, match="wilbur"):
            hours_sync.sync(project.root, bundle, llm, today=date(2026, 12, 6))

    def test_retries_once_on_garbled_json_and_propagates_unavailable(self, project):
        _arrillaga_project(project)
        llm = ScriptedLLM("not json", json.dumps(_arrillaga_payload()))
        res = hours_sync.sync(project.root, _bundle(), llm, today=date(2026, 12, 6))
        assert res["changed_halls"] == []
        assert len(llm.prompts) == 2

        with pytest.raises(Unavailable):
            hours_sync.sync(
                project.root, _bundle(), ScriptedLLM(Unavailable("quota")),
                today=date(2026, 12, 6),
            )

    def test_chain_falls_through_on_timeout_error_to_next_model(self, project):
        from bsdm.llm import Chain

        _arrillaga_project(project)
        chain = Chain([
            ScriptedLLM(Unavailable("429")),
            ScriptedLLM(LLMError("Read timed out")),
            ScriptedLLM(json.dumps(_arrillaga_payload())),
        ])
        res = hours_sync.sync(project.root, _bundle(), chain, today=date(2026, 12, 6))
        assert res["changed_halls"] == []
