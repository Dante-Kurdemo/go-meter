# Contributing to Go Meter

Thanks for helping improve Go Meter. The project is a small, dependency-light Python desktop app (PyQt5 + optional Conky).

## Development setup

Install the essentials on Debian or Ubuntu.

```bash
sudo apt install python3 python3-pyqt5 fonts-dejavu-core desktop-file-utils
```

Run from a checkout without installing.

```bash
./start.sh --demo
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m unittest discover -s tests
desktop-file-validate go-meter.desktop
```

The test suite is offline. Mock provider responses and redirect all file access to temporary directories. The install tests run the real shell scripts under an isolated home. For a manual X11 check, install `conky-all` and `wmctrl`. Test with and without a tray and verify the Qt panel on Wayland when available.

## Code guide

| Module | Responsibility |
|---|---|
| `meter.py`, `gom/app.py` | CLI, Qt coordinator, background readers, provider selection and runtime status |
| `gom/opencode.py` | Global JSON or JSONC, key resolution and read-only SQLite aggregation |
| `gom/api.py` | Network policy, provider adapters, response validation and pricing |
| `gom/models.py`, `gom/format.py` | Usage records, aggregation and number formatting |
| `gom/config.py`, `gom/paths.py` | INI validation, desktop arguments, private paths and atomic writes |
| `gom/desktop.py`, `gom/ui.py`, `gom/render.py` | Settings, tray, dashboard, Conky and Qt rendering |
| `gom/i18n.py` | English and Polish UI text |
| `installer.py` | Shared per-user install and removal logic |

## Pull requests

1. Keep changes focused and preserve existing behavior unless the change is intentional.
2. Add or update tests for logic changes.
3. Never commit real API keys, tokens, account balances, screenshots with personal data or machine-specific paths.
4. Keep user-facing documentation in English (the UI itself supports English and Polish).
5. Run `git diff --check` and the test suite before opening a PR.

## Adding a provider adapter

Adapters live in `gom/api.py`. Include the following in a provider change.

- Use `_host_matches` in `provider_kind()` to detect the adapter. Review any new default API origin separately in `_DEFAULT_BASE` and `_api_base()`.
- Validate the JSON. Return USD as `Decimal` and preserve unknown costs as `None`.
- Connect balance, limits and usage in `fetch_provider_snapshot()`. Preserve partial coverage and local fallback.
- Use exact provider and model IDs in `fetch_pricing()`. Leave prices empty when no matching catalog exists.
- Cover malformed responses, host restrictions and key handling with offline tests.

Send API keys only to the selected provider's allowed origin. Keep redirects disabled, honor local-only mode and exclude credentials from errors, status files, subprocesses and pricing caches.
