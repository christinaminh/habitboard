"""Named screens, such as the one in the living room."""

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from datetime import time
from enum import StrEnum


class NightMode(StrEnum):
    ON = "on"
    DIM = "dim"
    OFF = "off"


@dataclass(frozen=True)
class Night:
    """What a screen does at night. If both times are the same, it is always night."""

    mode: NightMode = NightMode.DIM
    starts_at: time = time(22)
    ends_at: time = time(7)


@dataclass(frozen=True)
class Screen:
    id: int
    slug: str
    """The name used in the screen's address, such as /screen/living-room."""
    name: str
    default_person_id: int | None = None
    """Whose habits to show by default. None shows everyone."""
    idle_seconds: int = 60
    """How long after the last touch to return to the default view, or to the dark at night."""
    night: Night = Night()


def make_slug(name: str, taken: Collection[str] = ()) -> str:
    """Turn a screen's name into a short, unique name for its address."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "screen"
    slug, number = base, 1
    while slug in taken:
        number += 1
        slug = f"{base}-{number}"
    return slug
