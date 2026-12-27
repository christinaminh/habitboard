import json
import re
from pathlib import Path

import habitboard.web
from habitboard.core.reasons import STUDIES, Topic

STATIC = Path(habitboard.web.__file__).parent / "static"


def test_every_string_the_board_uses_exists() -> None:
    strings = json.loads((STATIC / "i18n/en.json").read_text("utf-8"))
    code = "\n".join(file.read_text("utf-8") for file in (STATIC / "js").rglob("*.js"))
    used = set(re.findall(r"\bt\('(\w+)'", code))
    prefixes = set(re.findall(r"\bt\(`(\w+_)\$\{", code))

    assert used and prefixes == {
        "consistency_",
        "encourage_",
        "page_",
        "status_",
        "streak_",
        "suggest_",
        "time_",
        "topic_",
        "why_",
    }
    assert used <= strings.keys()
    unused = {key for key in strings if key not in used and not key.startswith(tuple(prefixes))}
    assert not unused


def test_every_study_has_its_words() -> None:
    strings = json.loads((STATIC / "i18n/en.json").read_text("utf-8"))

    assert set(STUDIES) == set(Topic) - {Topic.NONE}
    for topic in STUDIES:
        assert strings[f"topic_{topic}"]
        assert len(strings[f"why_{topic}"]) <= 90
