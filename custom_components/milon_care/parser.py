"""Pure parsing helpers for milon care API responses (no Home Assistant imports).

The ``stats`` endpoint returns ClickHouse-style JSON: ``meta`` (column list),
``data`` (one object per training record) and ``rows`` (count). Field names
used here come from that ``meta`` block. Units are taken as delivered:
weights in kg, durations in seconds, distance in metres (to be confirmed
against real data, see README).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any


KCAL_IN_JOULE = 4184

SIDE_LABELS = {"de_de": {"left": "links", "right": "rechts"}}


@dataclass
class DeviceSet:
    """One record of one device in a training session."""

    time: datetime
    device_id: int | None
    device: str
    exercise: str | None
    family: str | None
    category: str | None  # "s" strength, "c" cardio
    weight: float | None  # average weight in kg (t_aw, grams in the API)
    max_weight: float | None  # kg (t_mw, grams in the API)
    reps: int | None  # t_moves
    duration: int | None  # t_d
    power: float | None  # t_apw
    distance: float | None  # t_dist
    avg_hr: int | None  # t_ahr
    stars: int | None  # t_stars
    # Weight while lowering, kg (t_adw). Higher than `weight` in eccentric mode.
    ecc_weight: float | None = None
    work: float | None = None  # mechanical work in joules (t_ws)
    mode: str | None = None  # t_mode, e.g. "excentric"
    quality: int | None = None  # t_quality, 0-100

    @property
    def volume(self) -> float:
        """Weight x reps, as the milonME NEXT app counts it.

        With an eccentric weight the app uses the mean of the lifting and the
        lowering weight (checked against the app on 2026-12-11: 7026 kg).
        """
        if self.category != "s" or not self.weight or not self.reps:
            return 0.0
        weight = float(self.weight)
        if self.ecc_weight:
            weight = (weight + float(self.ecc_weight)) / 2
        return weight * int(self.reps)

    @property
    def energy_kcal(self) -> float | None:
        """Mechanical work in kcal, the figure the app shows as "kcal"."""
        if self.work is None:
            return None
        return self.work / KCAL_IN_JOULE

    def as_dict(self) -> dict[str, Any]:
        return {
            "time": self.time.isoformat(),
            "device": self.device,
            "exercise": self.exercise,
            "family": self.family,
            "category": self.category,
            "weight": self.weight,
            "max_weight": self.max_weight,
            "reps": self.reps,
            "duration": self.duration,
            "power": self.power,
            "distance": self.distance,
            "avg_hr": self.avg_hr,
            "stars": self.stars,
            "ecc_weight": self.ecc_weight,
            "mode": self.mode,
            "quality": self.quality,
            "energy_kcal": round(self.energy_kcal, 2) if self.energy_kcal is not None else None,
            "volume": round(self.volume, 1),
        }


@dataclass
class Session:
    """All records of one calendar day (local time)."""

    day: date
    sets: list[DeviceSet] = field(default_factory=list)

    @property
    def start(self) -> datetime:
        return min(s.time for s in self.sets)

    @property
    def end(self) -> datetime:
        return max(s.time for s in self.sets)

    @property
    def devices(self) -> int:
        return len({s.device_id or s.device for s in self.sets})

    @property
    def strength_sets(self) -> list[DeviceSet]:
        return [s for s in self.sets if s.category == "s"]

    @property
    def volume(self) -> float:
        return _num(round(sum(s.volume for s in self.sets), 1)) or 0

    @property
    def max_weight(self) -> float | None:
        values = [
            v
            for s in self.strength_sets
            for v in (s.max_weight, s.weight)
            if v is not None
        ]
        return max(values) if values else None

    @property
    def duration(self) -> int | None:
        values = [s.duration for s in self.sets if s.duration is not None]
        return sum(values) if values else None

    @property
    def energy_kcal(self) -> float | None:
        values = [s.energy_kcal for s in self.sets if s.energy_kcal is not None]
        return round(sum(values), 1) if values else None

    @property
    def distance(self) -> float | None:
        values = [s.distance for s in self.sets if s.distance]
        return sum(values) if values else None

    @property
    def reps(self) -> int | None:
        values = [s.reps for s in self.strength_sets if s.reps is not None]
        return sum(values) if values else None


@dataclass
class StrengthValue:
    """Latest result of milon's strength measurement on one machine."""

    device_id: int
    exercise_id: str
    device: str
    exercise: str | None
    value: float
    # One-sided tests come with the day only, all others with the exact time.
    measured: datetime | date | None
    side: str | None = None  # "left"/"right", None when both sides work together
    side_label: str | None = None

    @property
    def name(self) -> str:
        name = f"{self.device} – {self.exercise}" if self.exercise else self.device
        return f"{name} ({self.side_label})" if self.side_label else name


@dataclass
class TrainingSummary:
    sessions: list[Session]
    # Latest known record per device (for "weight per device" tracking).
    latest_per_device: dict[str, DeviceSet]

    @property
    def last(self) -> Session | None:
        return self.sessions[-1] if self.sessions else None

    def sessions_since(self, now: datetime, days: int) -> int:
        cutoff = (now - timedelta(days=days)).date()
        return sum(1 for s in self.sessions if s.day > cutoff)


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def _kg(value: Any) -> float | None:
    """Convert a weight from grams (as delivered by the API) to kg."""
    grams = _num(value)
    if grams is None:
        return None
    return _num(round(grams / 1000, 2))


def _ts(value: Any, tz: tzinfo) -> datetime | None:
    number = _num(value)
    if number is None or number <= 0:
        return None
    if number > 1e12:  # milliseconds
        number /= 1000
    return datetime.fromtimestamp(number, tz)


def build_device_catalogue(device_types: Any) -> dict[int, dict[str, Any]]:
    """Map device type id -> {name, family, exercises{id: name}}."""
    catalogue: dict[int, dict[str, Any]] = {}
    if not isinstance(device_types, list):
        return catalogue
    for item in device_types:
        if not isinstance(item, dict) or "id" not in item:
            continue
        exercises = {}
        for ex in item.get("exercises") or []:
            names = ex.get("name") or {}
            exercises[str(ex.get("id"))] = names
        catalogue[int(item["id"])] = {
            "name": item.get("name") or f"Device {item['id']}",
            "family": item.get("family"),
            "exercises": exercises,
        }
    return catalogue


def _exercise_name(
    catalogue_entry: dict[str, Any] | None, raw: Any, language: str
) -> str | None:
    if raw in (None, ""):
        return None
    if catalogue_entry:
        names = catalogue_entry["exercises"].get(str(raw))
        if names:
            return names.get(language) or names.get("en_gb") or next(iter(names.values()))
    return str(raw)


def stats_rows(stats: Any) -> list[dict[str, Any]]:
    """Extract the record list from a ``stats`` response."""
    if isinstance(stats, dict):
        rows = stats.get("data")
    else:
        rows = stats
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict) and not r.get("is_deleted")]


def last_day_rows(stats: Any, tz: tzinfo) -> list[dict[str, Any]]:
    """Raw records of the most recent training day (for diagnostics)."""
    rows = []
    for row in stats_rows(stats):
        when = _ts(row.get("t"), tz)
        if when is not None:
            rows.append((when.date(), row))
    if not rows:
        return []
    last = max(day for day, _ in rows)
    return [row for day, row in rows if day == last]


def summarize(
    stats: Any,
    catalogue: dict[int, dict[str, Any]],
    tz: tzinfo,
    language: str = "de_de",
) -> TrainingSummary:
    """Group ``stats`` records into daily sessions."""
    by_day: dict[date, list[DeviceSet]] = defaultdict(list)
    latest: dict[str, DeviceSet] = {}

    for row in stats_rows(stats):
        when = _ts(row.get("t"), tz)
        if when is None:
            continue
        device_id = _num(row.get("d_id"))
        device_id = int(device_id) if device_id is not None else None
        entry = catalogue.get(device_id) if device_id is not None else None
        device_name = (entry or {}).get("name") or (
            f"Device {device_id}" if device_id is not None else "Unknown"
        )
        record = DeviceSet(
            time=when,
            device_id=device_id,
            device=device_name,
            exercise=_exercise_name(entry, row.get("d_exercise"), language),
            family=row.get("d_family") or (entry or {}).get("family"),
            category=row.get("d_category"),
            weight=_kg(row.get("t_aw")),
            max_weight=_kg(row.get("t_mw")),
            reps=_num(row.get("t_moves")),
            duration=_num(row.get("t_d")),
            power=_num(row.get("t_apw")),
            distance=_num(row.get("t_dist")),
            avg_hr=_num(row.get("t_ahr")),
            stars=_num(row.get("t_stars")),
            ecc_weight=_kg(row.get("t_adw")),
            work=_num(row.get("t_ws")),
            mode=row.get("t_mode") or None,
            quality=_num(row.get("t_quality")),
        )
        by_day[when.date()].append(record)
        key = device_name if not record.exercise else f"{device_name} – {record.exercise}"
        if key not in latest or latest[key].time <= when:
            latest[key] = record

    sessions = [
        Session(day=day, sets=sorted(sets, key=lambda s: s.time))
        for day, sets in sorted(by_day.items())
    ]
    return TrainingSummary(sessions=sessions, latest_per_device=latest)


def strength_values(
    data: Any,
    catalogue: dict[int, dict[str, Any]],
    tz: tzinfo,
    language: str = "de_de",
) -> dict[str, StrengthValue]:
    """Latest ``strength/<auid>`` value per machine and exercise.

    Keys are built from the milon ids, so they do not depend on the language.
    """
    rows = data.get("data") if isinstance(data, dict) else data
    result: dict[str, StrengthValue] = {}
    if not isinstance(rows, list):
        return result
    for row in rows:
        if not isinstance(row, dict):
            continue
        device_id = _num(row.get("d_id"))
        value = _num(row.get("ikm_avg_value"))
        if device_id is None or value is None:
            continue
        device_id = int(device_id)
        entry = catalogue.get(device_id)
        raw_exercise = row.get("exercise")
        exercise_id = "" if raw_exercise is None else str(raw_exercise)
        measured = _ts(row.get("t_s"), tz)
        key = f"{device_id}_{exercise_id}"
        known = result.get(key)
        if known and known.measured and (not measured or measured < known.measured):
            continue
        result[key] = StrengthValue(
            device_id=device_id,
            exercise_id=exercise_id,
            device=(entry or {}).get("name") or f"Device {device_id}",
            exercise=_exercise_name(entry, raw_exercise, language),
            value=value,
            measured=measured,
        )
    return result


def strength_test_values(
    data: Any,
    catalogue: dict[int, dict[str, Any]],
    language: str = "de_de",
) -> dict[str, StrengthValue]:
    """Latest ``ikm-tests/trends/<auid>`` value per machine, exercise and side.

    ``strength/<auid>`` leaves out one-sided tests (seen on the Q Rotator), this
    endpoint has them. Tests with both sides get the same key as there.
    """
    rows = data.get("rows") if isinstance(data, dict) else None
    result: dict[str, StrengthValue] = {}
    for row in rows if isinstance(rows, list) else []:
        trends = row.get("strength_trends") if isinstance(row, dict) else None
        for trend in trends if isinstance(trends, list) else []:
            if not isinstance(trend, dict):
                continue
            device_id = _num(trend.get("device_id"))
            latest: tuple[date, float] | None = None
            for test in trend.get("history") or []:
                if not isinstance(test, dict):
                    continue
                value = _num(test.get("value"))
                try:
                    day = date.fromisoformat(str(test.get("date"))[:10])
                except ValueError:
                    continue
                if value is not None and (latest is None or day >= latest[0]):
                    latest = (day, value)
            if device_id is None or latest is None:
                continue
            device_id = int(device_id)
            entry = catalogue.get(device_id)
            raw_exercise = trend.get("exercise")
            exercise_id = "" if raw_exercise is None else str(raw_exercise)
            side = str(trend.get("execution") or "").lower()
            if side == "bilateral":
                side = ""
            key = f"{device_id}_{exercise_id}" + (f"_{side}" if side else "")
            result[key] = StrengthValue(
                device_id=device_id,
                exercise_id=exercise_id,
                device=(entry or {}).get("name") or f"Device {device_id}",
                exercise=_exercise_name(entry, raw_exercise, language),
                value=latest[1],
                measured=latest[0],
                side=side or None,
                side_label=SIDE_LABELS.get(language, {}).get(side, side) or None,
            )
    return result


def body_age(data: Any) -> dict[str, Any]:
    """Flatten ``bodyAge/read/<auid>`` into a dict of ages."""
    rows = (data or {}).get("rows") if isinstance(data, dict) else None
    if not rows:
        return {}
    row = rows[-1]
    muscle = row.get("muscleAge") or {}
    return {
        "age": _num(row.get("age")),
        "bio_age": _num(row.get("bioAge")),
        "muscle_age": _num(muscle.get("bioAge")),
        "cardio_age": _num((row.get("cardioAge") or {}).get("bioAge")),
        "mobility_age": _num((row.get("mobilityAge") or {}).get("bioAge")),
        "muscle_groups": {
            group: _num((values or {}).get("bioAge"))
            for group, values in (muscle.get("muscleGroups") or {}).items()
        },
    }


def paired_studios(data: Any) -> list[dict[str, Any]]:
    """Normalise ``studio/getPairedUserStudioInfo`` to a list of dicts."""
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    if isinstance(data, dict):
        for key in ("data", "studios", "items"):
            if isinstance(data.get(key), list):
                return [d for d in data[key] if isinstance(d, dict)]
        return [data] if data else []
    return []


def studio_name(studio: dict[str, Any]) -> str | None:
    for key in ("studioname", "studioName", "name", "displayName", "title"):
        if studio.get(key):
            return str(studio[key])
    nested = studio.get("studio")
    if isinstance(nested, dict):
        return studio_name(nested)
    return None
