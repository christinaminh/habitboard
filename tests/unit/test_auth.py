import pytest

from habitboard.auth import (
    FAILURE_WINDOW_SECONDS,
    MAX_FAILURES,
    Auth,
    TooManyAttemptsError,
    WrongPasswordError,
    hash_password,
    verify_password,
)
from habitboard.storage.store import Store


def test_passwords_are_salted_and_checked() -> None:
    stored = hash_password("correct horse")

    assert "correct" not in stored
    assert stored != hash_password("correct horse")
    assert verify_password("correct horse", stored)
    assert not verify_password("Correct horse", stored)


def test_too_many_wrong_passwords(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    seconds = [0.0]
    # Hashing is slow on purpose, and is tested above.
    monkeypatch.setattr("habitboard.auth.verify_password", lambda password, _: password == "right")
    store.save_password_hash("stored")
    auth = Auth(store, clock=lambda: seconds[0])

    for _ in range(MAX_FAILURES):
        with pytest.raises(WrongPasswordError):
            auth.login("wrong", "phone")
    with pytest.raises(TooManyAttemptsError) as blocked:
        auth.login("right", "phone")
    assert blocked.value.retry_after == FAILURE_WINDOW_SECONDS + 1
    assert auth.login("right", "laptop")

    seconds[0] = FAILURE_WINDOW_SECONDS
    assert auth.login("right", "phone")
