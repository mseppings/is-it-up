from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Machine:
    host: str
    alias: str
    alert: bool


def load_config(path: Path) -> list[Machine]:
    if not path.exists():
        raise ConfigError(
            f"Config file not found at {path}. "
            f"Copy config.example.toml to config.toml and edit it."
        )

    with path.open("rb") as f:
        data = tomllib.load(f)

    raw_machines = data.get("machines")
    if not raw_machines:
        raise ConfigError(f"{path} has no [[machines]] entries.")
    if not isinstance(raw_machines, list):
        raise ConfigError(f"{path}: 'machines' must be an array of tables.")

    machines: list[Machine] = []
    for i, entry in enumerate(raw_machines):
        if not isinstance(entry, dict):
            raise ConfigError(f"{path}: machine #{i + 1} is not a table.")

        host = entry.get("host")
        if not host or not isinstance(host, str):
            raise ConfigError(
                f"{path}: machine #{i + 1} is missing a string 'host' field."
            )

        alias = entry.get("alias", host)
        if not isinstance(alias, str):
            raise ConfigError(
                f"{path}: machine {host!r} has a non-string 'alias'."
            )

        alert = entry.get("alert", False)
        if not isinstance(alert, bool):
            raise ConfigError(
                f"{path}: machine {host!r} has a non-boolean 'alert'."
            )

        machines.append(Machine(host=host, alias=alias, alert=alert))

    return machines
