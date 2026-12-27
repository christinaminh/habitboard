import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from habitboard.core.household import Avatar, AvatarKind
from habitboard.demo import load_demo
from habitboard.storage.database import Database
from habitboard.storage.store import Store
from habitboard.storage.transfer import BadExportError, read_export
from tests.unit.test_images import PNG

NOW = datetime(2026, 6, 10, 12, tzinfo=UTC)
IMAGE = "0123456789abcdef" * 2


@pytest.fixture
def full(store: Store) -> Store:
    """A household that uses every kind of data."""
    load_demo(store, NOW)
    store.save_password_hash("secret")
    store.add_image(IMAGE, PNG)
    [ada, bo, _] = store.people()
    store.update_person(
        type(ada)(ada.id, "Ada", ada.color, Avatar(AvatarKind.IMAGE, IMAGE), joined_on=None)
    )
    habit = store.habits()[0]
    store.update_habit(type(habit)(**{**vars(habit), "archived_on": date(2026, 6, 1)}))
    store.restore_habit(habit.id, date(2026, 6, 5))  # Leaves a pause
    store.archive_person(bo.id, NOW)
    store.cancel(store.completions()[-1].id, NOW)
    store.add_screen("Hall", ada.id, 30)
    return store


def exported(store: Store) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(store.export("1.2.3", NOW).model_dump_json())
    return result


def test_a_round_trip_changes_nothing(full: Store, tmp_path: Path) -> None:
    database = Database(tmp_path / "other.db")
    database.migrate()
    other = Store(database)
    other.save_password_hash("other secret")
    content = exported(full)

    copy = other.replace_with(read_export(json.dumps(content).encode()), NOW)

    assert exported(other) == content
    # The order is kept, but numbered from 0.
    for read in (Store.people, Store.habits):
        old, new = (read(where, include_archived=True) for where in (full, other))
        assert [replace(item, sort_order=0) for item in new] == [
            replace(item, sort_order=0) for item in old
        ]
    assert other.daily_totals() == full.daily_totals()
    assert other.reasons() == full.reasons() != {}
    assert other.image(IMAGE) == PNG
    assert other.password_hash() == "other secret"
    assert (tmp_path / copy).exists()


def test_no_secrets_are_exported(full: Store) -> None:
    full.add_session("token-hash", NOW, NOW + timedelta(days=1))

    text = json.dumps(exported(full))

    assert "secret" not in text
    assert "token-hash" not in text


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (["format"], "other"),
        (["version"], 2),
        (["household", "time_zone"], "Mars/Olympus"),
        (["people", 0, "archived_at"], "yesterday"),
        (["people", 0, "extra"], 1),
        (["people", 1, "id"], 1),
        (["habits", 0, "owner_id"], 99),
        (["habits", 0, "rules"], []),
        (["habits", 0, "rules", 0, "schedule"], {"kind": "hourly"}),
        (["completions", 0, "habit_id"], 99),
        (["completions", 0, "amount"], 0),
        (["images", IMAGE], "PHN2Zy8+"),
        (["images"], {}),
        (["screens", 0, "slug"], "../x"),
    ],
)
def test_bad_files_change_nothing(full: Store, path: list[Any], value: object) -> None:
    before = exported(full)
    content = exported(full)
    target: Any = content
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value

    with pytest.raises(BadExportError):
        full.replace_with(read_export(json.dumps(content).encode()), NOW)

    assert exported(full) == before


@pytest.mark.parametrize("data", [b"", b"[]", b"\xff", b"{}"])
def test_other_files_are_refused(data: bytes) -> None:
    with pytest.raises(BadExportError):
        read_export(data)
