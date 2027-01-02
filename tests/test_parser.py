"""Tests for the pure parsing helpers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from custom_components.milon_care.parser import (
    body_age,
    build_device_catalogue,
    paired_studios,
    strength_test_values,
    strength_values,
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


# Real Q-series circuit (2026-12-11), as the API delivered it: lifting weight,
# lowering weight (grams), reps, mechanical work (J). The milonME NEXT app
# showed 7026 kg and 85 kcal for this session.
REAL_CIRCUIT = [
    (535, 40000, 48000, 10, 27934), (535, 41000, 49000, 9, 25209), (535, 41000, 49000, 9, 25796),
    (533, 40000, 48000, 10, 19284), (533, 40000, 48000, 10, 19031), (533, 40000, 48000, 10, 19423),
    (534, 29000, 35000, 10, 14300), (534, 29000, 35000, 10, 14340), (534, 29000, 35000, 9, 12958),
    (531, 31000, 37000, 10, 11649), (531, 32000, 38000, 9, 12005), (531, 33000, 40000, 10, 12596),
    (536, 19000, 23000, 10, 13383), (536, 20000, 24000, 10, 14078), (536, 21000, 25000, 10, 14469),
    (532, 47000, 56000, 12, 32720), (532, 48000, 58000, 12, 33872), (532, 49000, 59000, 11, 31788),
]


def test_real_circuit_matches_app_totals():
    rows = [
        strength_row(DAY1 + 70 * i, d_id, 0, reps, t_aw=aw, t_mw=aw, t_adw=adw, t_ws=ws, t_mode="excentric")
        for i, (d_id, aw, adw, reps, ws) in enumerate(REAL_CIRCUIT)
    ]
    session = summarize(stats_response(rows), _catalogue(), TZ).last
    assert session.devices == 6
    assert len(session.sets) == 18
    assert round(session.volume) == 7026  # app: 7026 kg
    assert round(session.energy_kcal) == 85  # app: 85 kcal
    assert session.max_weight == 49
    assert session.sets[0].ecc_weight == 48


def test_strength_latest_value_per_machine():
    rows = [
        {"d_id": 537, "exercise": 1, "ikm_avg_value": 120, "t_s": DAY2},
        {"d_id": 537, "exercise": 1, "ikm_avg_value": 110, "t_s": DAY1},
        {"d_id": 99999, "exercise": 1, "ikm_avg_value": 40, "t_s": DAY1},
        {"d_id": 532, "exercise": 1, "ikm_avg_value": None, "t_s": DAY1},
        "unexpected",
    ]
    values = strength_values({"data": rows}, _catalogue(), TZ)
    assert set(values) == {"537_1", "99999_1"}
    assert values["537_1"].value == 120
    assert values["537_1"].name == "Q LEG PRESS – Leg Press"
    assert values["537_1"].measured == datetime.fromtimestamp(DAY2, TZ)
    assert values["99999_1"].device == "Device 99999"


def test_strength_empty_or_missing():
    for data in (None, [], {}, {"data": []}, {"data": None}):
        assert strength_values(data, _catalogue(), TZ) == {}


def _trend(d_id, execution, *history):
    return {
        "device_id": d_id,
        "exercise": "1",
        "execution": execution,
        "history": [{"date": d, "value": v} for d, v in history],
    }


def _trends(*trends):
    return {"rows": [{"success": True, "strength_trends": list(trends)}], "scope": "strength"}


def test_strength_tests_one_sided():
    data = _trends(
        _trend(546, "right", ("2026-02-10", 30), ("2026-01-10", 28)),
        _trend(546, "left", ("2026-02-10", 29)),
        _trend(537, "bilateral", ("2026-02-10", 150)),
        _trend(532, "bilateral", ("kaputt", 5), ("2026-02-10", None)),
        "unexpected",
    )
    values = strength_test_values(data, _catalogue())
    assert set(values) == {"546_1_right", "546_1_left", "537_1"}
    right = values["546_1_right"]
    assert (right.value, right.side) == (30, "right")
    assert right.measured.isoformat() == "2026-02-10"
    assert right.name == "Q ROTATOR KOMBI – Rotator (rechts)"
    assert values["537_1"].side is None
    assert values["537_1"].name == "Q LEG PRESS – Leg Press"
    english = strength_test_values(data, _catalogue(), "en_gb")
    assert english["546_1_left"].name == "Q ROTATOR KOMBI – Rotator (left)"


def test_strength_tests_empty_or_missing():
    for data in (None, [], {}, {"rows": []}, {"rows": None}, _trends(), {"rows": [{"strength_trends": None}]}):
        assert strength_test_values(data, _catalogue()) == {}
