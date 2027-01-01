# aiopvpc (fork for PVPC Next)

Simple aio library to download Spanish electricity hourly prices.

Made to support the [**`PVPC Next`** HomeAssistant integration](https://github.com/privatecoder/ha-pvpc-next).

---

## Install

Use Python 3.11 or newer and Git. From this checkout run `poetry install`
with Poetry 2, or `python -m pip install .` inside a virtual environment.
The package pins a specific Git revision of `spanish-pvpc-holidays`.
PVPC Next bundles its own copy of this fork.

---

## Usage

```python
import asyncio
import aiohttp
from datetime import UTC, datetime
from aiopvpc import PVPCData

async def main():
    async with aiohttp.ClientSession() as session:
        pvpc_handler = PVPCData(session=session, tariff="2.0TD")
        esios_data = await pvpc_handler.async_update_all(
            current_data=None, now=datetime.now(UTC)
        )
        if esios_data.availability.get("PVPC"):
            print(pvpc_handler.states["PVPC"])

asyncio.run(main())
```

Pass the previous result as `current_data` on subsequent calls to reuse prices.
Timestamps are UTC and prices are in EUR/kWh. Set `local_timezone` to
`Atlantic/Canary` for the Canary Islands. The default is `Europe/Madrid`.

The public archive provides PVPC. For private indicators, pass an API token
from your application's credential store and request the desired `sensor_keys`.
An indexed price requires both `PVPC` and `ADJUSTMENT`. A rejected token
raises `BadApiTokenAuthError` during refresh. `check_api_token` returns false
for missing or rejected credentials and raises on transient failures.

### Tariff period CLI

The package also exposes a small CLI to inspect tariff periods and holiday source:

```bash
# default source is csv
poetry run aiopvpc-tariff
poetry run aiopvpc-tariff --source csv
poetry run aiopvpc-tariff --source python-holidays
```

---

## Fetch schedule

The caller schedules updates. Tomorrow's prices are requested from 20:20
Madrid time, subject to publication. The client checks local calendar days
including 23- and 25-hour days. It retries missing prices on later updates,
keeps valid cached hours and pauses the affected indicator after HTTP 403 or
429. The in-memory cache ends with the client process.

The default CSV source covers the current year. The async client warms the
calendar outside the event loop, uses `python-holidays` for the next year
and falls back to it if CSV is unavailable. A failed CSV load is retried
on the next refresh. Period countdowns measure elapsed time across DST.

## Development

```bash
poetry run pytest
poetry run ruff check --no-fix aiopvpc/
poetry run ruff format --check aiopvpc/
poetry run mypy aiopvpc/
```

The default suite uses offline fixtures and requires 95% coverage.
The `real_api_call` marker selects optional network tests.

---

## License

MIT License. See the [LICENSE](LICENSE) file.
