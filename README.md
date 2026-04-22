# Is It Up

Is It Up is a desktop app that displays a simple UI with a list of machines and whether they are "up" based on network connectivity.

## Features

- Loads a list of machines from a project-local `config.toml` file
- Each machine can have a display alias
- Pings every machine every 10 seconds via ICMP and shows current Up/Down status
- Optional per-machine alerts: fire a desktop notification when a host transitions Up→Down or Down→Up

## Stack

Python 3.11+ with `customtkinter` for the UI, `ping3` for ICMP, and `plyer` for desktop notifications. See [DESIGN.md](DESIGN.md) for architecture details.

## Getting Started

```bash
pip install -r requirements.txt
cp config.example.toml config.toml   # then edit to add your machines
python -m is_it_up
```

## Config

Project-local `config.toml`:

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