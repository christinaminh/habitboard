import pytest

from habitboard.core.screens import make_slug


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Living room", "living-room"),
        ("  Kid's  Room! ", "kid-s-room"),
        ("Küche", "kuche"),
        ("居間", "screen"),
    ],
)
def test_slugs_are_safe_in_an_address(name: str, slug: str) -> None:
    assert make_slug(name) == slug


def test_slugs_are_unique() -> None:
    assert make_slug("Bedroom", ["bedroom"]) == "bedroom-2"
    assert make_slug("Bedroom", ["bedroom", "bedroom-2"]) == "bedroom-3"
