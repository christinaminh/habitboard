"""Named screens, such as the one in the living room."""

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass


@dataclass(frozen=True)
class Screen:
    id: int
    slug: str
    """The name used in the screen's address, such as /screen/living-room."""
    name: str
    default_person_id: int | None = None
    """Whose habits to show by default. None shows everyone."""
    idle_seconds: int = 60
    """How long after the last touch to return to the default view."""


def make_slug(name: str, taken: Collection[str] = ()) -> str:
    """Turn a screen's name into a short, unique name for its address."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "screen"
    slug, number = base, 1
    while slug in taken:
        number += 1
        slug = f"{base}-{number}"
    return slug
