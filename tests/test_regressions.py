"""Offline failures seen during cross-project review."""

import asyncio
import io
import zipfile
from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import ClientError
from pvpc_holidays import PVPCError

from aiopvpc.const import KEY_PVPC, REFERENCE_TZ, UTC_TZ
from aiopvpc.parser import extract_prices_from_esios_token
from aiopvpc.pvpc_data import BadApiTokenAuthError, PVPCData
from aiopvpc.pvpc_tariff import get_current_and_next_price_periods
from tests.conftest import MockAsyncSession, TZ_TEST

DAY = datetime(2021, 6, 1, 10, tzinfo=REFERENCE_TZ)


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapped", [False, True])
async def test_oversize_payload_is_rejected(wrapped, caplog):
    session = MockAsyncSession()
    payload = b" " * (2 * 1024 * 1024 + 1)
    if wrapped:
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("PVPC", payload)
        payload = stream.getvalue()
    session.responses_public[DAY.date()] = payload
    await PVPCData(session=session).async_update_all(None, DAY)
    assert "size limit" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 429])
async def test_provider_refusal_is_not_immediately_retried(status):
    session = MockAsyncSession(status=status)
    session.headers = {"Retry-After": "600"}
    client = PVPCData(session=session)
    await client.async_update_all(None, DAY)
    await client.async_update_all(None, DAY)
    assert session.call_count == 1


@pytest.mark.asyncio
async def test_validation_never_sends_empty_token():
    session = MockAsyncSession()
    assert not await PVPCData(session=session).check_api_token(DAY)
    assert session.call_count == 0


def test_incomplete_pinned_csv_is_not_cached(monkeypatch):
    def calendar(year, source):
        if source == "csv":
            return {date(year, 11, 1), date(year, 12, 6), date(year + 1, 1, 1)}
        return {date(year, 1, 1)}

    monkeypatch.setattr("aiopvpc.pvpc_tariff.get_pvpc_holidays", calendar)
    jan = datetime(2027, 1, 1, 12, tzinfo=REFERENCE_TZ)
    assert get_current_and_next_price_periods(jan, False)[0] == "P3"


def test_pinned_calendar_in_english_excludes_good_friday(monkeypatch):
    def calendar(year, source):
        assert source == "python-holidays"
        return {date(year, 3, 26): "Good Friday"}

    monkeypatch.setattr("aiopvpc.pvpc_tariff.get_pvpc_holidays", calendar)
    friday = datetime(2027, 3, 26, 12, tzinfo=REFERENCE_TZ)
    assert (
        get_current_and_next_price_periods(friday, False, "python-holidays")[0] == "P1"
    )


@pytest.mark.asyncio
async def test_wrong_indicator_cannot_replace_daily_prices():
    session = MockAsyncSession()
    session.responses_token["1001"][DAY.date()]["indicator"]["id"] = 1739
    result = await PVPCData(session=session, api_token="synthetic").async_update_all(
        None, DAY
    )
    assert not result.availability[KEY_PVPC]


@pytest.mark.asyncio
async def test_auth_failure_is_safe_and_does_not_follow_redirects(caplog):
    session = MockAsyncSession(status=401)
    session.get = Mock(wraps=session.get)
    marker = "synthetic-only"
    client = PVPCData(session=session, api_token=marker)
    with pytest.raises(BadApiTokenAuthError) as error:
        await client.async_update_all(None, DAY)
    assert marker not in str(error.value)
    assert session.get.call_args.kwargs["allow_redirects"] is False
    session.exc = ClientError(marker)
    await client.async_update_all(None, DAY)
    assert marker not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [[], [{"Dia": "01/06/2021", "PCB": "nan"}]])
async def test_invalid_archive_cannot_create_hourly_prices(bad):
    session = MockAsyncSession()
    session.responses_public[DAY.date()] = {"PVPC": bad}
    result = await PVPCData(session=session).async_update_all(None, DAY)
    assert not result.sensors[KEY_PVPC]


@pytest.mark.asyncio
async def test_missing_public_hour_cannot_shift_later_prices():
    session = MockAsyncSession()
    session.responses_public[DAY.date()]["PVPC"].pop(2)
    result = await PVPCData(session=session).async_update_all(None, DAY)
    assert not result.sensors[KEY_PVPC]


@pytest.mark.asyncio
async def test_partial_hourly_cache_is_repaired():
    session = MockAsyncSession()
    client = PVPCData(session=session)
    result = await client.async_update_all(None, DAY)
    del result.sensors[KEY_PVPC][DAY.astimezone(UTC_TZ)]
    result = await client.async_update_all(result, DAY)
    assert result.availability[KEY_PVPC]
    assert session.call_count == 2


@pytest.mark.asyncio
async def test_seasonal_offset_uses_requested_date():
    client = PVPCData(
        session=MockAsyncSession(), local_timezone=UTC_TZ, api_token="synthetic"
    )
    result = await client.async_update_all(None, DAY)
    assert result.availability[KEY_PVPC]
    assert min(result.sensors[KEY_PVPC]) == datetime(2021, 6, 1, tzinfo=UTC_TZ)


@pytest.mark.asyncio
async def test_canary_last_hour_uses_local_day_on_cold_start():
    now = DAY.replace(hour=23, tzinfo=TZ_TEST)
    result = await PVPCData(
        session=MockAsyncSession(), local_timezone=TZ_TEST
    ).async_update_all(None, now)
    assert result.availability[KEY_PVPC]


@pytest.mark.asyncio
async def test_old_cache_cannot_suppress_evening_download():
    client = PVPCData(session=MockAsyncSession())
    result = await client.async_update_all(None, DAY)
    result.sensors[KEY_PVPC].update(
        {DAY + timedelta(hours=i): 0.1 for i in range(10, 32)}
    )
    later = datetime(2021, 10, 30, 21, tzinfo=REFERENCE_TZ)
    result = await client.async_update_all(result, later)
    assert result.availability[KEY_PVPC]
    assert len(result.sensors[KEY_PVPC]) == 49


@pytest.mark.parametrize(
    "field,value",
    [
        ("value", float("inf")),
        ("value", True),
        ("datetime", "2024-03-09T10:00:00"),
        ("datetime", "2024-03-09T10:15:00+01:00"),
    ],
)
def test_invalid_private_price_is_rejected(field, value):
    data = MockAsyncSession().responses_token["1001"][DAY.date()]
    data["indicator"]["values"][0][field] = value
    with pytest.raises(ValueError):
        extract_prices_from_esios_token(data, KEY_PVPC, "Península")


@pytest.mark.parametrize("month,day,hours", [(3, 28, 31), (10, 31, 57)])
def test_elapsed_hours_across_clock_changes(month, day, hours):
    start = datetime(2021, month, day, tzinfo=REFERENCE_TZ)
    _, _, delta = get_current_and_next_price_periods(start, False, "python-holidays")
    assert delta == timedelta(hours=hours)


@pytest.mark.asyncio
async def test_csv_rollover_and_outage_never_download_on_loop(monkeypatch):
    calls = []

    def calendar(year, source):
        if source == "csv":
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                pytest.fail("CSV I/O on the event loop")
            calls.append(year)
            if year == 2027 and calls.count(year) == 1:
                raise PVPCError("unavailable")
        return {date(year, 1, 1), date(year, 1, 6)}

    monkeypatch.setattr("aiopvpc.pvpc_tariff.get_pvpc_holidays", calendar)
    client = PVPCData(session=MockAsyncSession())
    now = datetime(2026, 12, 31, 22, tzinfo=REFERENCE_TZ)
    client._update_prices_series = AsyncMock(return_value={now.astimezone(UTC_TZ): 0.1})
    await client.async_update_all(None, now)
    assert calls == [2026]
    jan = now + timedelta(hours=14)
    client._update_prices_series.return_value = {jan.astimezone(UTC_TZ): 0.2}
    await client.async_update_all(None, jan)
    assert client.sensor_attributes[KEY_PVPC]["period"] == "P3"
    await client.async_update_all(None, jan)
    assert calls == [2026, 2027, 2027]
