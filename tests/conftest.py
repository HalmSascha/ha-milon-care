"""Shared fixtures."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
AUID = 12345


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def stats_response(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a ClickHouse-style stats response with the real column list."""
    meta = load("stats_meta.json")
    columns = [m["name"] for m in meta]
    data = [{c: row.get(c) for c in columns} | {"is_deleted": row.get("is_deleted", 0)} for row in rows]
    return {"meta": meta, "data": data, "rows": len(data)}


def strength_row(t: int, d_id: int, aw: int, moves: int, **extra: Any) -> dict[str, Any]:
    return {
        "auid": AUID,
        "t": t,
        "d_id": d_id,
        "d_category": "s",
        "d_family": "Q",
        "d_manufacturer": "milon",
        "d_exercise": "1",
        "d_mode": "circle",
        "t_d": 60,
        # The API delivers weights in grams.
        "t_aw": aw * 1000,
        "t_mw": (aw + 5) * 1000,
        "t_moves": moves,
        "t_stars": 4,
        **extra,
    }


def cardio_row(t: int, d_id: int, seconds: int, dist: int) -> dict[str, Any]:
    return {
        "auid": AUID,
        "t": t,
        "d_id": d_id,
        "d_category": "c",
        "d_family": "Q",
        "d_manufacturer": "milon",
        "d_exercise": "1",
        "t_d": seconds,
        "t_dist": dist,
        "t_apw": 110,
    }


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield
