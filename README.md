# Go Meter

Track **OpenCode usage on your Linux desktop**. See requests, tokens, cache reads and recorded costs by provider, model and UTC day. The local dashboard works without an API key. Supported providers can also show balance, limits and model prices.

<p align="center">
  <img src="assets/widget-preview.svg" width="31%" alt="Go Meter desktop widget showing sample balance and seven days of activity">
  <img src="assets/dashboard-preview.svg" width="66%" alt="Go Meter dashboard showing seven days of sample requests, tokens, costs and prices by model">
</p>

Both screenshots use the offline demo. Go Meter never runs models, tops up accounts or edits OpenCode settings.

## Try it in a minute

From a checkout or extracted source archive, install the required packages on Debian or Ubuntu and open the demo.

```bash
sudo apt install python3 python3-pyqt5 fonts-dejavu-core
bash start.sh --demo
```

The demo uses sample data. It skips OpenCode configuration, keys, usage history and network requests. Close it with **Quit**. To see your own usage without contacting any provider, run OpenCode at least once, then start a local session.

```bash
bash start.sh --local-only
```

Go Meter requires Linux, Python 3.9+ and PyQt5. The floating Qt panel works without Conky. On X11, install `conky-all` with Imlib2 and optionally `wmctrl` for first-workspace placement. On Wayland, the default is Qt and the compositor controls placement.

## Install or update

Run as your desktop user. The installer uses `/usr/bin/python3` by default. Set `PYTHON` to another interpreter with PyQt5 if needed.

```bash
bash install.sh
~/.local/bin/go-meter
```

This installs the application in `$XDG_DATA_HOME/go-meter` (usually `~/.local/share/go-meter`), adds a **Go Meter** menu entry with an **Open demo** action and creates the command in `~/.local/bin`. Add that directory to your `PATH` to use `go-meter` from any terminal.

- Run `go-meter --demo` for sample data or `go-meter --local-only` for a session with provider requests disabled.
- A second launch opens the running dashboard. Quit the existing instance before changing startup flags. Demo runs separately.
- To update, quit Go Meter and run `bash install.sh` again from the new checkout. Settings and saved keys are kept.
- For a custom location, set `PREFIX` to a dedicated empty application directory and `BIN_DIR` to a command directory. Use the same absolute paths and Python interpreter when updating or uninstalling.

### Remove

Quit Go Meter, then run one command from the checkout.

```bash
bash uninstall.sh          # Keep settings, saved keys and state
bash uninstall.sh --purge  # Also delete the Go Meter configuration, saved keys and state
```

Both commands remove the Go Meter login entry. A manifest records the installed files and their checksums. Updates and removal preserve unrelated files and locally modified program files. Keep the installation directory dedicated to the app. OpenCode files are left untouched.

## First run

1. **Check the provider.** Auto follows the `model` field in the global [OpenCode configuration](https://opencode.ai/docs/config/). Without a default model, it uses the most recently active provider in the last 30 UTC days, then the first configured provider. Project overrides and interactive model changes are outside this scope.
2. **Choose a view.** Open **Settings → General** in the dashboard or tray. Select a provider, corner, scale, model count, compact mode and startup behavior. **Advanced (INI)** exposes the full [settings template](settings.ini). The interface is English-only.
3. **Explore usage.** Select Today, 7 days or 30 days and switch between Models, Days and Costs. Click a heading to sort. Share is based on request count. Costs filters for positive recorded costs. The top cards always cover today and the last 30 days.
4. **Open the dashboard again.** Click the tray icon, double-click the floating Qt panel or run the command again. With a tray, closing the dashboard hides it. Without a tray, closing the window exits Go Meter.

### Live API access

Set **Settings → General → Live API access** to control outgoing requests.

| Setting | INI value | Behavior |
|---|---|---|
| Built-in hosts only (default) | `known` | Allow the built-in provider domains below and their `api.` hosts over HTTPS on port 443. Other providers still show local usage. |
| Off (local usage only) | `off` | Use the OpenCode database without requesting balance, limits or prices. |
| Include custom API URLs | `all` | Also allow configured provider URLs, including generic balance checks. Enable this only if you trust every configured `baseURL`. |

A provider key is sent to the selected API origin. A configured address that fails validation disables that request. HTTP is accepted only for `localhost`, `127.0.0.1` or `[::1]` with custom URLs enabled. Requests use GET, block redirects and read at most 8 MiB per response, or 16 MiB for public catalogs. An in-progress refresh may finish after you change settings.

| Provider ID or domain | Optional live data |
|---|---|
| `getvibe` · `getvibeapi.com` | Balance and key limit from `/api/key/usage`, activity from `/v1/usage`, model and route prices from `/v1/pricing` |
| `opencode-go`, `opencode` · `opencode.ai` | Limits from `/inference/go/v1/usage`, balance from `/console/api/billing/status`, prices from the public `models.opencode.ai` catalog with `models.dev` fallback |
| `openrouter` · `openrouter.ai` | Credits and prices from `/api/v1/credits` and `/api/v1/models` |
| Other providers with a `baseURL` | With `network = all`, try `{base}/balance`, `{origin}/v1/balance`, then `{base}/dashboard/billing/subscription` and `{base}/dashboard/billing/usage`. Support varies by provider. |

OpenCode's public catalogs receive no API key. Prices are cached in memory for 30 minutes and matched by provider and exact model ID. IN/OUT is USD per million tokens. A star indicates possible pricing multipliers. Missing prices appear as a dash. The app never uses the price list to estimate missing costs.

### GetVibe account balance and key limit

When GetVibe reports `allowance: true`, `balanceUsd` is the remaining budget for the selected key. Go Meter shows **KEY LIMIT LEFT** and the cap (`spendLimit`) when available. It uses the amount returned by the API directly, since the key's reset period can differ from the calendar month.

To see both amounts, supply a second key for the **same account** that can read its full balance. Set `GETVIBE_ACCOUNT_API_KEY` in the app's environment or put the key alone in `~/.config/go-meter/keys/getvibe-account` (mode `0600`, owned by you). The environment value takes precedence for this optional lookup. Go Meter only requests `/api/key/usage` with that key, over HTTPS on `getvibeapi.com` or `api.getvibeapi.com` on port 443. Local-only mode, custom origins, identical keys and primary keys that already show account funds skip this request.

If the lookup succeeds, the dashboard shows **BALANCE** with the key budget underneath. The tray badge still shows the remaining key budget, including zero. Hover over the tray for both amounts. If the second key also returns an allowance or the lookup fails, the primary key's budget stays visible. Usage and prices always use the selected provider key.

### Keys and privacy

No key is required for local activity. To use live data, choose a provider and click **Change key**. The default keeps the key in memory for this session. Saving writes a **plaintext** file readable only by your user. **Remove saved key** deletes only the selected provider's Go Meter file. Environment, session, OpenCode and legacy keys can still apply.

The first available key wins, in this order.

1. The current session override for this provider.
2. `~/.config/go-meter/keys/<provider-id>` (special characters such as `/` are percent-encoded).
3. `<PROVIDER_ID>_API_KEY`, uppercased with punctuation replaced by underscores, such as `OPENCODE_GO_API_KEY`.
4. `provider.<id>.options.apiKey` in OpenCode, including `{env:NAME}` and `{file:path}`. Relative paths are resolved beside the selected configuration file.
5. The shared legacy `~/.config/go-meter/api-key`, only for `opencode` and `opencode-go`.

Use regular files owned by your user with mode `0600` for keys. Keep secrets out of `settings.ini`, screenshots and issue reports. External desktop helpers receive a limited environment.

The name `getvibe-account` is reserved for the optional balance file. A provider with that ID uses `keys/getvibe%2Daccount` for its own saved key. Provider IDs never automatically inherit `GETVIBE_ACCOUNT_API_KEY`.

## Data and troubleshooting

| What you see | What to check |
|---|---|
| No database or unreadable database | Run OpenCode first. Check the path, permissions and schema. Supported SQLite layouts use `session_message` or the older `message` table. |
| Wrong provider | Select it manually. Go Meter reads `~/.config/opencode/opencode.json`, falling back to `opencode.jsonc`. Use `GO_METER_OPENCODE_CONFIG` to choose another trusted file. |
| LOCAL or no balance | Local reporting works independently. Check API access, provider support and key priority. A 401 means the provider rejected the key. |
| PARTIAL | A provider returned incomplete coverage or only some requests succeeded. Check the dashboard note and the time of the last read. |
| No desktop widget | Check `[desktop] mode`. Use `window` to force Qt, `auto` for automatic selection or `off` for dashboard and tray only. |

Local usage is read in the background about every 10 seconds from `~/.local/share/opencode/opencode.db` in SQLite read-only mode. Set `GO_METER_OPENCODE_DB` to override the path. Standard XDG data, config, state and runtime directories are respected.

Each local assistant message with token data counts as one request. Tokens are input plus output. Cache reads are shown separately. Provider activity rows take precedence over local rows, even when marked partial. They are never added together. A failed provider report falls back to local rows. All periods use UTC and include today.

An explicit zero cost is valid. Missing costs appear as a dash in the table. If any row in the 30-day window lacks a cost, the widget uses tokens throughout. A calendar-month summary never fills the rolling 30-day card. Missing history is distinct from a successful read with zero activity.

Go Meter creates `~/.config/go-meter/settings.ini` on first normal launch. A minimal configuration for local usage is below.

```ini
[monitor]
provider = auto
network = off
interval = 60

[desktop]
mode = auto
corner = bottom_right
scale = 0.9
top_models = 3
compact = no
show_only_main_screen = yes
```

For status bars, the running app publishes a private `status.json` in `$XDG_RUNTIME_DIR/go-meter-<uid>/` (usually under `/run/user/<uid>`). It includes provider, model, balance, limits, usage, source, coverage and timestamps. Unknown amounts or counts are JSON `null`. The historical field `month_cost` means **trailing 30 days**. The file is removed on normal exit.

For GetVibe, `balance` is the main displayed amount. `balance_kind` is `account` or `key_allowance`, and `allowance` is true in the latter case. Use `account_balance`, `key_remaining` and `spend_limit` to read the three amounts separately. `key_allowance` describes the primary key even when the main display shows the account balance.

## Development

Run the offline test suite from the repository root.

```bash
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m unittest discover -s tests
```

See [Contributing](CONTRIBUTING.md) for the module guide and adapter checklist, [Security](SECURITY.md) for private reporting and the [Changelog](CHANGELOG.md) for release notes.

## License

[MIT](LICENSE)
