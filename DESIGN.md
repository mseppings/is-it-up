# Design

## Tech Stack

- **Language**: Python 3.11+ (for stdlib `tomllib`)
- **GUI**: `customtkinter` — modern-looking, themeable wrapper over tkinter
- **Pinging**: `ping3` (ICMP)
- **Config**: TOML (stdlib `tomllib`)
- **Notifications**: native `osascript` on macOS; `plyer` everywhere else (plyer's macOS backend requires the deprecated `pyobjus` and is unreliable)
- **Concurrency**: `threading` + `queue.Queue` for thread-safe UI updates

## File Layout

```
is_it_up/
  __init__.py
  __main__.py        # entry point
  config.py          # load/validate config.toml
  pinger.py          # ICMP ping + background poller thread
  notifier.py        # desktop notifications on state change
  ui.py              # customtkinter window and status rows
config.toml          # user config (gitignored)
config.example.toml  # committed example
requirements.txt
```

## Config Format

Project-local `./config.toml`:

```toml
[[machines]]
host = "192.168.1.1"
alias = "Router"
alert = true

[[machines]]
host = "github.com"
alias = "GitHub"
alert = false
```

Fields:
- `host` (required): hostname or IP to ping
- `alias` (optional): display name; falls back to `host` if omitted
- `alert` (optional, default `false`): whether to notify on Up↔Down transitions

## Runtime Behavior

- On launch, read `config.toml` and render one row per machine.
- Each row shows: status dot (green=up, red=down, grey=unknown), alias, host, last-checked timestamp.
- A background poller thread ticks every 10 seconds and pings all hosts in parallel via a thread pool.
- Results are pushed onto a thread-safe queue; the Tk main loop drains the queue on a `after(250ms)` tick and updates rows.
- Previous state per host is tracked in memory. On a true transition (Up→Down or Down→Up), machines with `alert = true` fire a desktop notification: e.g. "Router is DOWN" / "Router is back UP". The initial ping result is not treated as a transition.

## Out of Scope (initial version)

- Editing the config from the UI
- Persisting history across restarts
- Ping latency graphs
- Per-host custom poll intervals
