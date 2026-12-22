# Changelog

## 2.2.0 - 2026-12-22

### Added
- User-level `install.sh` / `uninstall.sh`, `go-meter` command, desktop launcher and SVG icon.
- Simple General settings form (provider, language, corner, scale, model count, compact widget, main-screen mode, start-on-login) with the raw INI editor moved to an Advanced tab.
- Compact widget layout with balance and 7-day chart only (`[desktop] compact = yes`).
- Clear empty/error states in the widget and dashboard with a key-setup hint.
- English-first documentation, LICENSE, CONTRIBUTING and CHANGELOG.
- Automatic UI language from the system locale (`language = auto`).
- Local-only sessions with `--local-only` and a live API access selector. Custom API URLs require explicit opt-in.
- Support for a global `opencode.jsonc` file, XDG data directories and the older SQLite `message` layout.
- Private reporting instructions, offline integration tests and English demo screenshots.

### Changed
- Widget header keeps the `Go Meter` brand next to the active provider name.
- Larger model/price text and clearer localized `in/out` labels (`wej/wyj`) and `/1M` price headers.
- Provider switching clears stale rows immediately; provider usage rows no longer mix calendar-month spend with the trailing 30-day window.
- Explicit cost-known vs unknown handling; partial provider coverage is marked in the footer, dashboard and tray tooltip.
- Tray provider menu uses friendly names; dashboard status/tooltip show whether usage comes from the provider API or the local OpenCode database.
- Conky child processes receive a minimal environment whitelist instead of API keys.
- Strict provider hostname matching (no suffix spoofing).
- SQLite reads run outside the Qt event loop. Reopening Go Meter raises the running dashboard.
- Session keys take priority over saved keys. The key dialog defaults to session-only storage.

### Fixed
- Correct Polish plurals for request counts (`1 wywołanie`, `2 wywołania`, `5 wywołań`).
- Pricing cache/error isolation and peak-hour marker are preserved for all supported providers.
- Demo skips real OpenCode files. Invalid API URLs cannot fall back to another origin.
- Missing costs, recorded zeroes and unavailable history have distinct displays. Incomplete API responses clear stale data.
- Provider key removal preserves other credentials. Installation handles spaces in paths and removal preserves unrelated files.
- The Qt widget resizes when limits appear or disappear. The General and Advanced settings tabs share one draft.

## 2.1.0 - 2026-12-22

### Added
- Per-model input/output prices per 1M tokens in the desktop widget, the Models dashboard column and the tray tooltip.
- Provider-specific price sources: GetVibeAPI `/v1/pricing`, OpenCode catalog (`models.opencode.ai`, fallback `models.dev`), OpenRouter `/models`.
- 30-minute in-memory price cache; missing prices are shown as `—` and peak-hour multipliers are marked with `*`.

## 2.0.0 - 2026-12-22

### Added
- Universal OpenCode monitor for any provider. Active provider/model follows `~/.config/opencode/opencode.json`.
- Local OpenCode SQLite aggregation (calls, tokens, reasoning, cache, cost) for every provider.
- Provider adapters for GetVibeAPI, OpenCode Go, OpenRouter and generic OpenAI-compatible balance endpoints.
- Provider selector in the tray menu and `status.json` consumed by the Kai Side HUD.
- Dashboard tabs: Models, Days, Costs; PL/EN UI; main-screen-only mode.

## 1.6.0 - 2026-12-21

- Account balance card, EN/PL interface, language menu and main-screen-only mode.

## 1.1.0

- Initial public GoMeter 1.1 import.
