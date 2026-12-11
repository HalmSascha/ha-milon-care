"""Tests for the pure parsing helpers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from custom_components.milon_care.parser import (
    body_age,
    build_device_catalogue,
    paired_studios,
    studio_name,
    summarize,
)

from .conftest import cardio_row, load, stats_response, strength_row

TZ = ZoneInfo("Europe/Berlin")
DAY1 = int(datetime(2026, 12, 15, 17, 30, tzinfo=TZ).timestamp())
DAY2 = int(datetime(2026, 12, 17, 18, 0, tzinfo=TZ).timestamp())


def _catalogue():
    return build_device_catalogue(load("device_types.json"))


def test_catalogue_maps_names_and_exercises():
    cat = _catalogue()
    assert cat[537]["name"] == "Q LEG PRESS"
    assert cat[1600]["exercises"]["2"]["de_de"] == "Butterfly"


def test_empty_stats_gives_no_sessions():
    summary = summarize(stats_response([]), _catalogue(), TZ)
    assert summary.sessions == []
    assert summary.last is None
    assert summary.latest_per_device == {}


def test_sessions_grouped_per_local_day():
    rows = [
        strength_row(DAY1, 537, 80, 20),
        strength_row(DAY1 + 120, 532, 40, 18),
        cardio_row(DAY1 + 600, 501, 600, 4200),
        strength_row(DAY2, 537, 85, 20),
        strength_row(DAY2 + 60, 532, 40, 20, is_deleted=1),
    ]
    summary = summarize(stats_response(rows), _catalogue(), TZ)
    assert [s.day.isoformat() for s in summary.sessions] == ["2026-12-15", "2026-12-17"]

    first = summary.sessions[0]
    assert first.devices == 3
    assert first.volume == 80 * 20 + 40 * 18  # cardio adds no volume
    assert first.max_weight == 85  # t_mw = aw + 5
    assert first.reps == 38
    assert first.duration == 60 + 60 + 600
    assert first.distance == 4200

    # Deleted record is ignored, latest weight per device comes from day 2.
    last = summary.last
    assert last.devices == 1
    assert summary.latest_per_device["Q LEG PRESS – Leg Press"].weight == 85
    assert summary.latest_per_device["Q CHEST PRESS – Chest Press"].weight == 40


def test_german_exercise_names():
    rows = [strength_row(DAY1, 1600, 30, 15, d_exercise="2")]
    summary = summarize(stats_response(rows), _catalogue(), TZ, "de_de")
    assert summary.last.sets[0].exercise == "Butterfly"
    assert "X CHEST – Butterfly" in summary.latest_per_device


def test_millisecond_timestamps_and_unknown_device():
    rows = [strength_row(DAY1 * 1000, 99999, 10, 10)]
    summary = summarize(stats_response(rows), _catalogue(), TZ)
    assert summary.last.day.isoformat() == "2026-12-15"
    assert summary.last.sets[0].device == "Device 99999"


def test_sessions_since():
    rows = [strength_row(DAY1, 537, 80, 20), strength_row(DAY2, 537, 80, 20)]
    summary = summarize(stats_response(rows), _catalogue(), TZ)
    now = datetime(2026, 12, 21, 12, 0, tzinfo=TZ)
    assert summary.sessions_since(now, 7) == 2
    assert summary.sessions_since(now, 5) == 1
    assert summary.sessions_since(now, 4) == 0


def test_body_age_flattening():
    ages = body_age(load("body_age.json"))
    assert ages["bio_age"] == 38.5
    assert ages["muscle_age"] == 37.2
    assert ages["cardio_age"] is None
    assert ages["muscle_groups"]["legs"] == 39


def test_body_age_empty():
    assert body_age({"rows": []}) == {}
    assert body_age(None) == {}


def test_paired_studios_shapes():
    assert paired_studios([]) == []
    assert paired_studios([{"studioname": "Gym A"}]) == [{"studioname": "Gym A"}]
    assert paired_studios({"data": [{"name": "Gym B"}]}) == [{"name": "Gym B"}]
    assert studio_name({"studio": {"name": "Gym C"}}) == "Gym C"


def test_weights_are_converted_from_grams():
    # Real record shape (2026-12-11): t_aw 40500 means 40.5 kg on the machine.
    rows = [strength_row(DAY1, 532, 0, 12, t_aw=40500, t_mw=41000)]
    summary = summarize(stats_response(rows), _catalogue(), TZ)
    rec = summary.last.sets[0]
    assert rec.weight == 40.5
    assert rec.max_weight == 41
    assert summary.last.volume == 486
