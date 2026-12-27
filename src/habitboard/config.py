"""Server settings: defaults, then the config file, then environment variables."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

ENV_PREFIX = "HABITBOARD_"


class ConfigError(Exception):
    """The settings cannot be used."""


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    host: str = "127.0.0.1"
    port: int = Field(default=8080, ge=1, le=65535)
    data_dir: Path = Path("data")
    backup_dir: Path | None = None
    backup_keep: int = Field(default=30, ge=1, le=3650)
    backup_command: str = ""

    @property
    def backup_path(self) -> Path:
        return self.backup_dir or self.data_dir / "backups"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "habitboard.db"


def load_config(path: Path | None = None, env: Mapping[str, str] = os.environ) -> Config:
    """Read settings, for example `port` from the file or from HABITBOARD_PORT."""
    values: dict[str, Any] = {}
    if path is not None:
        try:
            loaded = yaml.safe_load(path.read_text("utf-8"))
        except (OSError, yaml.YAMLError) as error:
            raise ConfigError(f"cannot read {path}: {error}") from error
        if loaded is not None and not isinstance(loaded, dict):
            raise ConfigError(f"{path} must contain settings such as 'port: 8080'")
        values.update(loaded or {})
    for name in Config.model_fields:
        if value := env.get(ENV_PREFIX + name.upper()):
            values[name] = value
    try:
        return Config(**values)
    except (ValidationError, TypeError) as error:
        raise ConfigError(f"invalid settings: {error}") from error
