import importlib.machinery
import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[2] / "helpers/pi/kiosk/habitboard-backlight"
NIGHT = {"mode": "off", "starts_at": "22:00:00", "ends_at": "07:00:00"}


@pytest.fixture
def backlight() -> ModuleType:
    loader = importlib.machinery.SourceFileLoader("habitboard_backlight", str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "brightness").write_text("15\n")
    (tmp_path / "max_brightness").write_text("31\n")
    return tmp_path


@pytest.mark.parametrize(
    ("mode", "now", "awake", "expected"),
    [
        ("off", "21:59", False, 15),
        ("off", "22:00", False, 0),
        ("off", "03:00", True, 8),
        ("off", "07:00", False, 15),
        ("dim", "23:00", False, 3),
        ("dim", "23:00", True, 8),
        ("on", "23:00", False, 15),
    ],
)
def test_level(backlight: ModuleType, mode: str, now: str, awake: bool, expected: int) -> None:
    assert backlight.choose_level({**NIGHT, "mode": mode}, now, awake, 15, 31) == expected


def test_same_start_and_end_is_always_night(backlight: ModuleType) -> None:
    always = {**NIGHT, "ends_at": NIGHT["starts_at"]}

    assert all(backlight.is_night(always, now) for now in ("00:00", "12:00", "22:00", "23:59"))


def test_never_brighter_than_by_day(backlight: ModuleType) -> None:
    assert backlight.choose_level({**NIGHT, "mode": "dim"}, "23:00", False, 1, 31) == 1
    assert backlight.choose_level(None, "23:00", False, 15, 31) == 15


def test_day_level_comes_back(backlight: ModuleType, folder: Path) -> None:
    brightness, memory = folder / "brightness", folder / "state/day"
    panel = backlight.Panel(folder, memory)
    brightness.write_text("20")  # Someone made it brighter during the day.

    panel.set(0)
    assert brightness.read_text() == "0"

    # The power went out while it was off.
    after = backlight.Panel(folder, memory)
    after.set(after.day)
    assert brightness.read_text() == "20"
    assert not memory.exists()


def test_day_when_something_else_manages_the_display(backlight: ModuleType) -> None:
    assert backlight.choose_level(None, "23:00", False, 15, 31) == 15
