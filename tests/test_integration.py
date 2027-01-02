"""Config flow and setup tests against a mocked milon backend."""
from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import TextSelector, TextSelectorType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.milon_care.const import (
    API_BASE,
    CONF_AUID,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DOMAIN,
    LOGOUT_URL,
    TOKEN_URL,
)

from .conftest import AUID, load, stats_response, strength_row

PROFILE = {"auid": AUID, "firstname": "Erika", "lastname": "Muster", "email": "erika@example.com"}


def _tokens(refresh: str) -> dict:
    return {
        "access_token": "access-" + refresh,
        "expires_in": 300,
        "refresh_expires_in": 5184000,
        "refresh_token": refresh,
        "token_type": "Bearer",
    }


def _mock_api(
    aioclient_mock: AiohttpClientMocker, stats_rows=None, studios=None, strength=None, tests=None
) -> None:
    aioclient_mock.get(f"{API_BASE}/profile", json=PROFILE)
    aioclient_mock.get(f"{API_BASE}/stats", json=stats_response(stats_rows or []))
    aioclient_mock.get(f"{API_BASE}/device/deviceTypes", json=load("device_types.json"))
    aioclient_mock.get(
        f"{API_BASE}/studio/getPairedUserStudioInfo", json=studios if studios is not None else []
    )
    aioclient_mock.get(f"{API_BASE}/bodyAge/read/{AUID}", json=load("body_age.json"))
    aioclient_mock.get(f"{API_BASE}/strength/{AUID}", json={"data": strength or []})
    aioclient_mock.get(
        f"{API_BASE}/ikm-tests/trends/{AUID}", json={"rows": [{"strength_trends": tests or []}]}
    )


async def test_user_flow_stores_token_not_password(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    # First call: password grant, second: refresh grant while reading the profile.
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-1"))
    _mock_api(aioclient_mock)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: " erika@example.com ", CONF_PASSWORD: "secret"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "milon (Erika Muster)"
    data = result["data"]
    assert data[CONF_AUID] == AUID
    assert data[CONF_REFRESH_TOKEN] == "rt-1"
    assert data[CONF_EMAIL] == "erika@example.com"
    assert CONF_PASSWORD not in data
    assert "secret" not in str(data)

    # The password grant was sent as form data with the public client id.
    first_call = aioclient_mock.mock_calls[0]
    assert str(first_call[1]) == TOKEN_URL
    assert first_call[2]["grant_type"] == "password"
    assert first_call[2]["client_id"] == "milon-member"


async def test_user_flow_invalid_auth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(
        TOKEN_URL,
        status=401,
        json={"error": "invalid_grant", "error_description": "Invalid user credentials"},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: "x@example.com", CONF_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


def _assert_password_masked(result) -> None:
    """The password field of a form must be a password text selector."""
    field = result["data_schema"].schema[CONF_PASSWORD]
    assert isinstance(field, TextSelector)
    assert field.config["type"] == TextSelectorType.PASSWORD


async def test_password_masked_in_user_form(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    _assert_password_masked(result)


async def test_reauth_form_masked_and_updates_token(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-reauth"))
    _mock_api(aioclient_mock)

    result = await entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    _assert_password_masked(result)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "secret"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_REFRESH_TOKEN] == "rt-reauth"
    assert "secret" not in str(entry.data)


async def _setup(hass, aioclient_mock, **kwargs) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=str(AUID),
        data={CONF_EMAIL: "erika@example.com", CONF_AUID: AUID, CONF_REFRESH_TOKEN: "rt-old"},
    )
    entry.add_to_hass(hass)
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-new"))
    _mock_api(aioclient_mock, **kwargs)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_without_training_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, aioclient_mock)
    # Rotated refresh token is persisted.
    assert entry.data[CONF_REFRESH_TOKEN] == "rt-new"

    assert hass.states.get("binary_sensor.milon_studio_paired").state == "off"
    assert hass.states.get("sensor.milon_last_training").state == "unknown"
    assert hass.states.get("sensor.milon_trainings_total").state == "0"
    assert hass.states.get("sensor.milon_body_age").state == "38.5"
    # Unit follows the instance language (English in the test instance).
    assert hass.states.get("sensor.milon_body_age").attributes["unit_of_measurement"] == "years"
    assert hass.states.get("sensor.milon_cardio_age").state == "unknown"

    # The API was called with bearer token and API version header.
    stats_call = next(c for c in aioclient_mock.mock_calls if str(c[1]).endswith("/stats"))
    assert stats_call[3]["Authorization"] == "Bearer access-rt-new"
    assert stats_call[3]["x-api-version"] == "1.0.0"


async def test_setup_with_training_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    now = dt_util.now()
    t1 = int((now - timedelta(days=1)).timestamp())
    rows = [strength_row(t1, 537, 80, 20), strength_row(t1 + 90, 532, 40, 18)]
    await _setup(
        hass, aioclient_mock, stats_rows=rows, studios=[{"studioname": "Studio Test"}]
    )

    paired = hass.states.get("binary_sensor.milon_studio_paired")
    assert paired.state == "on"
    assert paired.attributes["studios"] == ["Studio Test"]

    assert hass.states.get("sensor.milon_last_training_devices").state == "2"
    # No work column in the fixture rows -> no energy value.
    assert hass.states.get("sensor.milon_last_training_energy").state == "unknown"
    assert hass.states.get("sensor.milon_last_training_volume").state == str(80 * 20 + 40 * 18)
    assert hass.states.get("sensor.milon_last_training_heaviest_weight").state == "85"
    assert hass.states.get("sensor.milon_trainings_last_7_days").state == "1"

    last = hass.states.get("sensor.milon_last_training")
    assert len(last.attributes["sets"]) == 2
    assert last.attributes["sets"][0]["device"] == "Q LEG PRESS"

    # One weight sensor per machine (language of the test instance is English).
    weight = hass.states.get("sensor.milon_weight_q_leg_press_leg_press")
    assert weight is not None
    assert weight.state == "80"
    assert weight.attributes["reps"] == 20


async def test_remove_entry_logs_out(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.post(LOGOUT_URL, status=204)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert any(str(c[1]) == LOGOUT_URL for c in aioclient_mock.mock_calls)


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=str(AUID),
        data={CONF_EMAIL: "erika@example.com", CONF_AUID: AUID, CONF_REFRESH_TOKEN: "rt-dead"},
    )
    entry.add_to_hass(hass)
    aioclient_mock.post(TOKEN_URL, status=400, json={"error": "invalid_grant"})
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_age_unit_in_german(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    hass.config.language = "de"
    await _setup(hass, aioclient_mock)
    ages = [s for s in hass.states.async_all("sensor") if s.attributes.get("unit_of_measurement") == "Jahre"]
    assert len(ages) == 4


async def test_diagnostics_raw_rows_redacted(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    from custom_components.milon_care.diagnostics import async_get_config_entry_diagnostics

    now = dt_util.now()
    t1 = int((now - timedelta(days=1)).timestamp())
    rows = [strength_row(t1, 537, 80, 20, suid=777, sid=910, d_serial="ABC123", gender="m", age=52, height=183, weight=82000)]
    entry = await _setup(hass, aioclient_mock, stats_rows=rows)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    raw = diag["last_day_raw"]
    assert len(raw) == 1
    assert raw[0]["t_aw"] == 80000
    assert raw[0]["auid"] == "**REDACTED**"
    assert raw[0]["d_serial"] == "**REDACTED**"
    for key in ("gender", "age", "height", "weight"):
        assert raw[0][key] == "**REDACTED**", key
    # Training values stay readable for unit checks.
    assert raw[0]["t_moves"] == 20
    assert "refresh_token" not in str(diag["entry"]) or diag["entry"]["refresh_token"] == "**REDACTED**"


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ({"status": 500}, "HTTP 500"),
        # aiohttp puts the full URL into the text of some errors.
        (
            {"exc": aiohttp.InvalidURL(f"{API_BASE}/strength/{AUID}")},
            "InvalidURL",
        ),
        ({"exc": TimeoutError()}, "TimeoutError"),
    ],
)
async def test_user_id_not_in_errors_or_log(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
    failure: dict,
    reason: str,
) -> None:
    from custom_components.milon_care.diagnostics import async_get_config_entry_diagnostics

    caplog.set_level(logging.DEBUG, logger="custom_components.milon_care")
    # The first matching mock wins, so these override the working endpoints.
    aioclient_mock.get(f"{API_BASE}/bodyAge/read/{AUID}", **failure)
    aioclient_mock.get(f"{API_BASE}/strength/{AUID}", **failure)
    entry = await _setup(hass, aioclient_mock)

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert set(diag["errors"]) == {"bodyAge", "strength"}
    assert all(reason in text for text in diag["errors"].values())
    assert str(AUID) not in str(diag)

    own_log = [
        r.getMessage() for r in caplog.records if r.name.startswith("custom_components.milon_care")
    ]
    assert any("strength" in line for line in own_log)
    assert not [line for line in own_log if str(AUID) in line]


async def _poll(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    async_fire_time_changed(
        hass, dt_util.utcnow() + entry.runtime_data.update_interval + timedelta(seconds=5)
    )
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_rotated_token_does_not_reload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data

    aioclient_mock.clear_requests()
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-rotated"))
    _mock_api(aioclient_mock)
    coordinator.client._expires_at = 0.0  # access token has run out
    await _poll(hass, entry)

    assert entry.data[CONF_REFRESH_TOKEN] == "rt-rotated"
    assert entry.runtime_data is coordinator
    # One poll, one fetch: a reload would read everything a second time.
    assert sum(str(c[1]).endswith("/stats") for c in aioclient_mock.mock_calls) == 1


async def test_changed_options_reload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 7200}
    )
    await hass.async_block_till_done()

    assert entry.runtime_data is not coordinator
    assert entry.runtime_data.update_interval == timedelta(seconds=7200)


async def test_reauth_reloads_once_without_usage_warning(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
) -> None:
    entry = await _setup(hass, aioclient_mock)
    coordinator = entry.runtime_data

    aioclient_mock.clear_requests()
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-reauth"))
    _mock_api(aioclient_mock)
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-secret"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_REFRESH_TOKEN] == "rt-reauth"
    assert entry.runtime_data is not coordinator
    # One reload: the training data is read once.
    assert sum(str(c[1]).endswith("/stats") for c in aioclient_mock.mock_calls) == 1
    # Home Assistant 2026.6 and later warns when a reload meets an update listener.
    assert not entry.update_listeners
    assert "update listener" not in caplog.text


def _strength(d_id: int, value: int, t_s: int = 1797350400) -> dict:
    return {"d_id": d_id, "exercise": 1, "ikm_avg_value": value, "t_s": t_s}


async def test_strength_sensor_without_training(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A machine set up by the studio shows up before the first training."""
    entry = await _setup(hass, aioclient_mock, strength=[_strength(537, 120)])

    state = hass.states.get("sensor.milon_strength_q_leg_press_leg_press")
    assert state is not None
    assert state.state == "120"
    assert state.attributes["device"] == "Q LEG PRESS"
    assert dt_util.parse_datetime(state.attributes["measured"]).timestamp() == 1797350400
    # Already in kg, unlike the weights of the sets, which arrive in grams.
    assert state.attributes["unit_of_measurement"] == "kg"
    assert state.attributes["device_class"] == "weight"
    assert hass.states.get("sensor.milon_weight_q_leg_press_leg_press") is None

    # A machine added later gets its sensor with the next poll, without a reload.
    aioclient_mock.clear_requests()
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-2"))
    _mock_api(aioclient_mock, strength=[_strength(537, 125), _strength(532, 60)])
    await _poll(hass, entry)
    assert hass.states.get("sensor.milon_strength_q_leg_press_leg_press").state == "125"
    assert hass.states.get("sensor.milon_strength_q_chest_press_chest_press").state == "60"


async def test_strength_kept_when_endpoint_fails(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    entry = await _setup(hass, aioclient_mock, strength=[_strength(537, 120)])

    aioclient_mock.clear_requests()
    aioclient_mock.post(TOKEN_URL, json=_tokens("rt-2"))
    aioclient_mock.get(f"{API_BASE}/strength/{AUID}", status=500)
    _mock_api(aioclient_mock)
    await _poll(hass, entry)

    assert "strength" in entry.runtime_data.data.errors
    assert hass.states.get("sensor.milon_strength_q_leg_press_leg_press").state == "120"


def _test(d_id: int, value: int, execution: str = "bilateral") -> dict:
    history = [{"date": "2026-02-10", "value": value}]
    return {"device_id": d_id, "exercise": "1", "execution": execution, "history": history}


async def test_one_sided_strength_test(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The Q Rotator is missing in `strength` and comes from `ikm-tests`."""
    rotator = "sensor.milon_strength_q_rotator_kombi_rotator_right"
    leg_press = "sensor.milon_strength_q_leg_press_leg_press"
    entry = await _setup(
        hass,
        aioclient_mock,
        strength=[_strength(537, 120)],
        tests=[_test(546, 30, "right"), _test(537, 120)],
    )
    state = hass.states.get(rotator)
    assert state.state == "30"
    assert state.attributes["side"] == "right"
    assert state.attributes["measured"] == "2026-02-10"
    # Known from both endpoints: one sensor, with the exact time.
    assert len([s for s in hass.states.async_all("sensor") if "_strength_" in s.entity_id]) == 2
    assert "T" in hass.states.get(leg_press).attributes["measured"]
    assert "side" not in hass.states.get(leg_press).attributes

    # Either endpoint may fail without losing the values of the other one.
    for failing in (f"ikm-tests/trends/{AUID}", f"strength/{AUID}"):
        aioclient_mock.clear_requests()
        aioclient_mock.post(TOKEN_URL, json=_tokens("rt-2"))
        aioclient_mock.get(f"{API_BASE}/{failing}", status=500)
        _mock_api(
            aioclient_mock, strength=[_strength(537, 125)], tests=[_test(546, 32, "right")]
        )
        await _poll(hass, entry)
        assert failing.split("/")[0] in entry.runtime_data.data.errors
        assert hass.states.get(rotator).state == ("30" if "ikm" in failing else "32")
        assert hass.states.get(leg_press).state == "125"
