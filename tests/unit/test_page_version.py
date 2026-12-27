from pathlib import Path

from habitboard.web.pages import page_version


def test_page_version_follows_the_files(tmp_path: Path) -> None:
    (tmp_path / "js").mkdir()
    script = tmp_path / "js" / "main.js"
    script.write_text("one")
    first = page_version(tmp_path)
    assert page_version(tmp_path) == first

    script.write_text("two")
    second = page_version(tmp_path)
    script.rename(tmp_path / "js" / "other.js")

    assert len({first, second, page_version(tmp_path)}) == 3
