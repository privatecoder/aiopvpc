# Changelog

## v5.1.1

- Remove credentials from authentication errors and suppress redirects on private requests. Bound response and ZIP sizes and delay retries after provider refusal.
- Validate hourly series and refresh missing local hours. Correct midnight handling in the Canary Islands and elapsed time across clock changes.
- Pin `spanish-pvpc-holidays` 1.1.1 and use an offline calendar during CSV failures and year transitions. Keep CSV downloads off the event loop.

## v5.1.0

- Require Python 3.11+, migrate to PEP 621 metadata, and check types and formatting in CI.
- Handle ZIP archives, incorrect media types and malformed responses. Distinguish invalid tokens from temporary errors and clear stale indexed prices.

## v5.0.2

- Start checking for tomorrow's prices at 20:20 Madrid time.

## [v5.0.1](https://github.com/privatecoder/aiopvpc/tree/v5.0.1) - 🐛 Fix partial data on first load with API token (2026-02-22)

[Full Changelog](https://github.com/privatecoder/aiopvpc/compare/v5.0.0...v5.0.1)

- 🐛 Fix partial sensor data on first coordinator refresh when using an API token: retry failed sensors after a short delay if some succeed and others are rate-limited
- 🔧 Fix test mock compatibility with Python 3.13+

## [v5.0.0](https://github.com/privatecoder/aiopvpc/tree/v5.0.0) - 🚀 Replace holidays with spanish-pvpc-holidays (2026-02-04)

[Full Changelog](https://github.com/privatecoder/aiopvpc/compare/v4.3.4...v5.0.0)

- ✨ **Replace [holidays library](https://pypi.org/project/holidays/) with [spanish-pvpc-holidays](https://github.com/privatecoder/spanish-pvpc-holidays)** as for PVPC pricing in 2.0 TD tariffs, there are some additional rules for holidays that count as such.
- ✨ Add some CLI tests

## [v4.3.4](https://github.com/privatecoder/aiopvpc/tree/v4.3.4) - 🚀 Bump dependencies (2026-01-28)

[Full Changelog](https://github.com/privatecoder/aiopvpc/compare/v4.3.3...v4.3.4)

- 🐛 Fix `async_timeout` dependency (also loosened `aiohttp`), incompatible with the pinned version in HA core (`async-timeout==4.0.3`)
- 🐛 Loosened `aiohttp` dependency for compatibility with older HA versions

## [v4.3.3](https://github.com/privatecoder/aiopvpc/tree/v4.3.3) - 🚀 Bump dependencies (2026-01-27)

[Full Changelog](https://github.com/privatecoder/aiopvpc/compare/v4.3.2...v4.3.3)

- 🚀 Bump min-version of (dev-) dependencies, especially holidays, to ensure up-to-date Holidays for Spain

## [v4.3.2](https://github.com/privatecoder/aiopvpc/tree/v4.3.2) - 🐛 Fix _no hardcoded holidays for 2026_ (2026-01-20)

[Full Changelog](https://github.com/privatecoder/aiopvpc/compare/v4.3.1...v4.3.2)

- 🐛 Fix crash due to missing Holidays for 2026, by replacing all hardcoded values with the [holidays library](https://pypi.org/project/holidays/) (#80)
- ✨ Changed some label- and variable-namings to better reflect their purpose
- ✨ Add debug logs
