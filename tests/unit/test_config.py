from pathlib import Path

import pytest

from habitboard.config import Config, ConfigError, load_config

EXAMPLE = Path(__file__).parents[2] / "config.example.yaml"


def test_defaults_match_the_example_file() -> None:
    assert load_config(env={}) == Config()
    assert load_config(EXAMPLE, env={}) == Config()


def test_environment_wins_over_the_file(tmp_path: Path) -> None:
    file = tmp_path / "config.yaml"
    file.write_text("port: 9000\nhost: 0.0.0.0\n", "utf-8")

    config = load_config(file, env={"HABITBOARD_PORT": "9001"})

    assert (config.host, config.port) == ("0.0.0.0", 9001)


@pytest.mark.parametrize("text", ["prot: 1", "port: many", "port: 0", "- list", "a: ["])
def test_mistakes_are_reported(tmp_path: Path, text: str) -> None:
    file = tmp_path / "config.yaml"
    file.write_text(text, "utf-8")

    with pytest.raises(ConfigError):
        load_config(file, env={})


def test_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.yaml", env={})


@pytest.mark.parametrize(
    ("text", "base_path"), [("/habits", "/habits"), ("/a/b/", "/a/b"), ("/", ""), ('""', "")]
)
def test_base_path(tmp_path: Path, text: str, base_path: str) -> None:
    file = tmp_path / "config.yaml"
    file.write_text(f"base_path: {text}\n", "utf-8")

    assert load_config(file, env={}).hosting.base_path == base_path


@pytest.mark.parametrize(
    "text",
    ["base_path: habits", "base_path: //a", "base_path: /a/..", "frame_ancestors: a; script-src *"],
)
def test_unsafe_hosting_is_refused(tmp_path: Path, text: str) -> None:
    file = tmp_path / "config.yaml"
    file.write_text(text, "utf-8")

    with pytest.raises(ConfigError):
        load_config(file, env={})


def test_who_manages_displays(tmp_path: Path) -> None:
    file = tmp_path / "config.yaml"
    file.write_text("manage_displays: false\nkeyboard_screens: kitchen, hallway,\n", "utf-8")

    hosting = load_config(file, env={}).hosting

    assert not hosting.manage_displays
    assert hosting.keyboard_screens == {"kitchen", "hallway"}
    assert load_config(env={}).hosting.keyboard_screens == frozenset()
