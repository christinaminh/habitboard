"""Add kiosk settings to the user's labwc rc.xml, keeping everything else."""

import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "http://openbox.org/3.4/rc"
HIDE_KEY = "W-A-h"


def q(tag: str) -> str:
    return f"{{{NS}}}{tag}"


def configure(path: Path) -> bool:
    """Return True if the file changed."""
    ET.register_namespace("", NS)
    root = ET.parse(path).getroot() if path.exists() else ET.Element(q("openbox_config"))
    if not root.tag.startswith("{"):
        sys.exit(f"{path}: unexpected root element {root.tag}; not changing it")
    before = ET.tostring(root)

    # Native touch events: multi-touch works and no pointer follows the finger.
    for touch in root.iter(q("touch")):
        touch.set("mouseEmulation", "no")

    keyboard = root.find(q("keyboard"))
    if keyboard is None:
        keyboard = ET.SubElement(root, q("keyboard"))
    if not any(k.get("key") == HIDE_KEY for k in keyboard.findall(q("keybind"))):
        bind = ET.SubElement(keyboard, q("keybind"), key=HIDE_KEY)
        ET.SubElement(bind, q("action"), name="WarpCursor", to="output", x="-1", y="-1")
        ET.SubElement(bind, q("action"), name="HideCursor")

    if ET.tostring(root) == before:
        return False
    backup = path.with_name(path.name + ".before-habitboard")
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return True


if __name__ == "__main__":
    print("labwc:", "updated" if configure(Path(sys.argv[1])) else "already configured")
