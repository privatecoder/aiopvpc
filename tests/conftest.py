"""Tests for aiopvpc."""

from __future__ import annotations

import json
import logging
import pathlib
import zoneinfo
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING

import aiohttp
import pytest
from pvpc_holidays import get_pvpc_holidays as _real_get_pvpc_holidays

from aiopvpc.pvpc_tariff import _national_p3_holidays

from aiopvpc.const import (
    ESIOS_INJECTION,
    ESIOS_MAG,
    ESIOS_MARKET_ADJUSTMENT,
    ESIOS_OMIE,
    ESIOS_PVPC,
    KEY_PVPC,
)

if TYPE_CHECKING:
    from aiopvpc.pvpc_data import EsiosApiData, PVPCData

TEST_EXAMPLES_PATH = pathlib.Path(__file__).parent / "api_examples"
TZ_TEST = zoneinfo.ZoneInfo("Atlantic/Canary")

_FIXTURE_DATA_2021_10_30 = "PVPC_CURV_DD_2021_10_30.json"
_FIXTURE_DATA_2021_10_31 = "PVPC_CURV_DD_2021_10_31.json"
_FIXTURE_DATA_2022_03_27 = "PVPC_CURV_DD_2022_03_27.json"
_FIXTURE_DATA_2021_06_01 = "PVPC_CURV_DD_2021_06_01.json"
_FIXTURE_ESIOS_PVPC_2021_10_30 = "PRICES_ESIOS_1001_2021_10_30.json"
_FIXTURE_ESIOS_PVPC_2021_10_31 = "PRICES_ESIOS_1001_2021_10_31.json"
_FIXTURE_ESIOS_PVPC_2021_06_01 = "PRICES_ESIOS_1001_2021_06_01.json"
_FIXTURE_ESIOS_PVPC_2024_03_09 = "PRICES_ESIOS_1001_2024_03_09.json"
_FIXTURE_ESIOS_INJECTION_2021_10_30 = "PRICES_ESIOS_1739_2021_10_30.json"
_FIXTURE_ESIOS_INJECTION_2021_10_31 = "PRICES_ESIOS_1739_2021_10_31.json"
_FIXTURE_ESIOS_INJECTION_2024_03_09 = "PRICES_ESIOS_1739_2024_03_09.json"
_FIXTURE_ESIOS_OMIE_2021_10_30 = "PRICES_ESIOS_10211_2021_10_30.json"
_FIXTURE_ESIOS_OMIE_2021_10_31 = "PRICES_ESIOS_10211_2021_10_31.json"
_FIXTURE_ESIOS_OMIE_2024_03_09 = "PRICES_ESIOS_10211_2024_03_09.json"
_FIXTURE_ESIOS_MAG_2024_03_09 = "PRICES_ESIOS_1900_2024_03_09.json"
_FIXTURE_ESIOS_ADJUSTMENT_2024_03_09 = "PRICES_ESIOS_2108_2024_03_09.json"

_DEFAULT_EMPTY_VALUE = {"message": "No values for specified archive"}
_DEFAULT_UNAUTH_MSG = "HTTP Token: Access denied (TEST)."


@pytest.fixture(autouse=True)
def _offline_holiday_source(request, monkeypatch):
    """Keep the suite hermetic: no live holiday downloads.

    The 'csv' holiday source downloads from seg-social.es at runtime, so
    unit tests redirect it to the offline 'python-holidays' source.
    Live tests opt out via the `real_api_call` marker.
    """
    if "real_api_call" in request.keywords:
        yield
        return

    def _offline_get_pvpc_holidays(year, source="csv", **kwargs):
        if source == "csv":
            source = "python-holidays"
        return _real_get_pvpc_holidays(year, source=source, **kwargs)

    _national_p3_holidays.cache_clear()
    monkeypatch.setattr(
        "aiopvpc.pvpc_tariff.get_pvpc_holidays", _offline_get_pvpc_holidays
    )
    yield
    _national_p3_holidays.cache_clear()


class _MockResponse:
    """Async context manager returned by MockAsyncSession.get()."""

    def __init__(self, session, url):
        self._session = session
        self._url = url

    async def __aenter__(self):
        self._session._resolve_url(self._url)
        return self._session

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass


class MockAsyncSession:
    """Mock GET requests to esios API."""

    status: int = 200
    _counter: int = 0
    _raw_response = None

    def __init__(self, status=200, exc=None, content_type="application/json"):
        """Set up desired mock response"""
        self.headers = {}
        self._raw_response = _DEFAULT_EMPTY_VALUE
        self.status = status
        self.exc = exc
        self.content_type = content_type
        self._last_url = ""

        self.responses_public = {
            date(2022, 3, 27): load_fixture(_FIXTURE_DATA_2022_03_27),
            date(2021, 10, 30): load_fixture(_FIXTURE_DATA_2021_10_30),
            date(2021, 10, 31): load_fixture(_FIXTURE_DATA_2021_10_31),
            date(2021, 6, 1): load_fixture(_FIXTURE_DATA_2021_06_01),
        }
        self.responses_token = {
            ESIOS_PVPC: {
                date(2021, 10, 30): load_fixture(_FIXTURE_ESIOS_PVPC_2021_10_30),
                date(2021, 10, 31): load_fixture(_FIXTURE_ESIOS_PVPC_2021_10_31),
                date(2021, 6, 1): load_fixture(_FIXTURE_ESIOS_PVPC_2021_06_01),
                date(2024, 3, 9): load_fixture(_FIXTURE_ESIOS_PVPC_2024_03_09),
            },
            ESIOS_INJECTION: {
                date(2021, 10, 30): load_fixture(_FIXTURE_ESIOS_INJECTION_2021_10_30),
                date(2021, 10, 31): load_fixture(_FIXTURE_ESIOS_INJECTION_2021_10_31),
                date(2024, 3, 9): load_fixture(_FIXTURE_ESIOS_INJECTION_2024_03_09),
            },
            ESIOS_MAG: {
                date(2024, 3, 9): load_fixture(_FIXTURE_ESIOS_MAG_2024_03_09),
            },
            ESIOS_OMIE: {
                date(2021, 10, 30): load_fixture(_FIXTURE_ESIOS_OMIE_2021_10_30),
                date(2021, 10, 31): load_fixture(_FIXTURE_ESIOS_OMIE_2021_10_31),
                date(2024, 3, 9): load_fixture(_FIXTURE_ESIOS_OMIE_2024_03_09),
            },
            ESIOS_MARKET_ADJUSTMENT: {
                date(2024, 3, 9): load_fixture(_FIXTURE_ESIOS_ADJUSTMENT_2024_03_09)
            },
        }

    async def json(self, *_args, **_kwargs):
        """Emulate aiohttp's strict content-type check in ClientResponse.json()."""
        if self.content_type != "application/json":
            raise aiohttp.ContentTypeError(
                SimpleNamespace(real_url=self._last_url),
                (),
                status=self.status,
                message=(
                    "Attempt to decode JSON with unexpected mimetype: "
                    f"{self.content_type}"
                ),
            )
        return self._raw_response

    @property
    def content(self):
        return self

    async def iter_chunked(self, size):
        payload = await self.read()
        for i in range(0, len(payload), size):
            yield payload[i:i+size]

    async def read(self, *_args, **_kwargs):
        """Return the raw body bytes, like aiohttp's ClientResponse.read()."""
        if isinstance(self._raw_response, (bytes, bytearray)):
            return bytes(self._raw_response)
        return json.dumps(self._raw_response).encode()

    def _resolve_url(self, url: str):
        """Resolve URL to set the appropriate response data."""
        self._counter += 1
        self._last_url = url
        if self.exc:
            raise self.exc

        prefix_public = "https://api.esios.ree.es/archives/"
        prefix_token = "https://api.esios.ree.es/indicators/"
        key = datetime.fromisoformat(url.split("=")[-1]).date()
        if url.startswith(prefix_token):
            indicator = url.removeprefix(prefix_token).split("?")[0]
            self._raw_response = self.responses_token.get(indicator, {}).get(
                key, _DEFAULT_UNAUTH_MSG
            )
        elif url.startswith(prefix_public) and key in self.responses_public:
            self._raw_response = self.responses_public[key]
        else:
            self._raw_response = _DEFAULT_EMPTY_VALUE

    def get(self, url: str, *_args, **_kwargs):
        """Return an async context manager for the request."""
        return _MockResponse(self, url)

    @property
    def call_count(self) -> int:
        """Return call counter."""
        return self._counter


def load_fixture(filename: str):
    """Load stored example for esios API response."""
    return json.loads((TEST_EXAMPLES_PATH / filename).read_text())


async def run_h_step(
    mock_session: MockAsyncSession,
    pvpc_data: PVPCData,
    api_data: EsiosApiData | None,
    start: datetime,
    should_fail: bool = False,
) -> tuple[datetime, EsiosApiData]:
    current_prices = api_data.sensors[KEY_PVPC] if api_data else {}
    if current_prices:
        logging.debug(
            "[Calls=%d]-> start=%s --> %s -> %s (%d prices)",
            mock_session.call_count,
            start,
            next(iter(current_prices)).strftime("%Y-%m-%d %Hh"),
            list(current_prices)[-1].strftime("%Y-%m-%d %Hh"),
            len(current_prices),
        )
    api_data = await pvpc_data.async_update_all(api_data, start)
    state_ok = pvpc_data.process_state_and_attributes(api_data, KEY_PVPC, start)
    assert should_fail is not state_ok
    start += timedelta(hours=1)
    return start, api_data


def check_num_datapoints(
    api_data: EsiosApiData, sensor_keys: tuple[str, ...], expected: int
):
    for key in sensor_keys:
        num_points = len(api_data.sensors[key])
        assert num_points == expected, (key, expected, num_points)
