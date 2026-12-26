import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[2] / "helpers/pi/kiosk/configure_labwc.py"
ORIGINAL = """<?xml version="1.0"?>
<openbox_config xmlns="http://openbox.org/3.4/rc">
  <touch deviceName="Some TouchScreen" mapToOutput="DSI-2" mouseEmulation="yes"/>
  <theme><name>Mine</name></theme>
</openbox_config>
"""


@pytest.fixture
def labwc() -> ModuleType:
    spec = importlib.util.spec_from_file_location("configure_labwc", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_updates_touch_and_keeps_other_settings(labwc: ModuleType, tmp_path: Path) -> None:
    rc = tmp_path / "rc.xml"
    rc.write_text(ORIGINAL, "utf-8")

    assert labwc.configure(rc) is True

    root = ET.parse(rc).getroot()
    touch = root.find(labwc.q("touch"))
    assert touch is not None
    assert touch.attrib == {
        "deviceName": "Some TouchScreen",
        "mapToOutput": "DSI-2",
        "mouseEmulation": "no",
    }
    assert root.findtext(f"{labwc.q('theme')}/{labwc.q('name')}") == "Mine"
    assert (tmp_path / "rc.xml.before-habitboard").read_text("utf-8") == ORIGINAL


def test_second_run_changes_nothing(labwc: ModuleType, tmp_path: Path) -> None:
    rc = tmp_path / "rc.xml"
    rc.write_text(ORIGINAL, "utf-8")
    labwc.configure(rc)
    first = rc.read_bytes()

    assert labwc.configure(rc) is False
    assert rc.read_bytes() == first


def test_creates_missing_file(labwc: ModuleType, tmp_path: Path) -> None:
    rc = tmp_path / "rc.xml"

    assert labwc.configure(rc) is True
    assert len(list(ET.parse(rc).getroot().iter(labwc.q("keybind")))) == 1
