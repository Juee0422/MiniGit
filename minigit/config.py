"""Repository configuration management (`.minigit/config.json`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .utils import MiniGitError, get_config_file, read_json, write_json

DEFAULT_USER_NAME = "MiniGit User"
DEFAULT_USER_EMAIL = "user@example.com"


def load_config(repo_root: Path) -> dict[str, Any]:
    """Load repository configuration, falling back to an empty dict."""
    data = read_json(get_config_file(repo_root), default={})
    if not isinstance(data, dict):
        raise MiniGitError("Invalid config.json format; expected a JSON object.")
    return data


def save_config(repo_root: Path, config: dict[str, Any]) -> None:
    """Persist repository configuration atomically."""
    write_json(get_config_file(repo_root), config)


def _split_key(key: str) -> tuple[str, str]:
    """Split a `section.name` configuration key and validate both parts."""
    if "." not in key:
        raise MiniGitError(
            f"Invalid config key '{key}'. Expected format '<section>.<key>' "
            "(for example: user.name)."
        )
    section, name = key.split(".", 1)
    if not section or not name or "." in name:
        raise MiniGitError(
            f"Invalid config key '{key}'. Expected format '<section>.<key>'."
        )
    return section, name


def set_config_value(repo_root: Path, key: str, value: str) -> None:
    """Set a configuration value such as `user.name` or `user.email`."""
    section, name = _split_key(key)
    cleaned = value.strip()
    if not cleaned:
        raise MiniGitError(f"Config value for '{key}' cannot be empty.")

    config = load_config(repo_root)
    section_data = config.get(section)
    if not isinstance(section_data, dict):
        section_data = {}
    section_data[name] = cleaned
    config[section] = section_data
    save_config(repo_root, config)


def get_config_value(repo_root: Path, key: str, default: str | None = None) -> str | None:
    """Get a configuration value, or `default` if it is not set."""
    section, name = _split_key(key)
    config = load_config(repo_root)
    section_data = config.get(section)
    if not isinstance(section_data, dict):
        return default
    value = section_data.get(name)
    return str(value) if value is not None else default


def list_config(repo_root: Path) -> list[tuple[str, str]]:
    """Return all configured `section.key` pairs sorted alphabetically."""
    config = load_config(repo_root)
    items: list[tuple[str, str]] = []
    for section in sorted(config):
        section_data = config[section]
        if isinstance(section_data, dict):
            for name in sorted(section_data):
                items.append((f"{section}.{name}", str(section_data[name])))
    return items


def get_author_string(repo_root: Path) -> str:
    """Return the commit author formatted as `Name <email>`."""
    name = get_config_value(repo_root, "user.name", DEFAULT_USER_NAME)
    email = get_config_value(repo_root, "user.email", DEFAULT_USER_EMAIL)
    return f"{name} <{email}>"
