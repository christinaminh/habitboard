"""The admin password and login sessions."""

import base64
import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import Lock

from habitboard.storage.store import Store

MIN_PASSWORD_LENGTH = 8
SESSION_LENGTH = timedelta(days=7)
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 300

# 32 MB for each guess, which slows down guessing but is light enough for a Raspberry Pi.
_COST = {"n": 2**15, "r": 8, "p": 3}


class WrongPasswordError(Exception):
    """The password does not match."""


class LoginRequiredError(Exception):
    """The request needs an admin who is logged in."""


class TooManyAttemptsError(Exception):
    """Someone has guessed wrong too often."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"try again in {retry_after} seconds")
        self.retry_after = retry_after


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = _derive(password, salt, **_COST)
    numbers = "$".join(str(_COST[name]) for name in ("n", "r", "p"))
    return f"scrypt${numbers}${_encode(salt)}${_encode(key)}"


def verify_password(password: str, stored: str) -> bool:
    kind, n, r, p, salt, key = stored.split("$")
    if kind != "scrypt":
        raise ValueError(f"unknown password hash: {kind}")
    derived = _derive(password, base64.b64decode(salt), int(n), int(r), int(p))
    return hmac.compare_digest(derived, base64.b64decode(key))


@dataclass
class _Limiter:
    """Blocks an address after repeated failures, until the oldest one is long enough ago."""

    clock: Callable[[], float]
    failures: dict[str, list[float]] = field(default_factory=dict)

    def check(self, address: str) -> None:
        now = self.clock()
        self.failures = {
            key: recent
            for key, times in self.failures.items()
            if (recent := [t for t in times if t > now - FAILURE_WINDOW_SECONDS])
        }
        times = self.failures.get(address, [])
        if len(times) >= MAX_FAILURES:
            raise TooManyAttemptsError(int(times[0] + FAILURE_WINDOW_SECONDS - now) + 1)

    def failed(self, address: str) -> None:
        self.failures.setdefault(address, []).append(self.clock())


class Auth:
    def __init__(
        self,
        store: Store,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._store = store
        self._now = now
        self._limiter = _Limiter(clock)
        # One guess at a time, so guessing in parallel uses neither more memory nor gets past the
        # limit.
        self._lock = Lock()

    def login(self, password: str, address: str) -> str:
        """Return a new session's token, or raise if the password is wrong."""
        self._check_password(password, address)
        return self.start_session()

    def start_session(self) -> str:
        token = secrets.token_urlsafe(32)
        now = self._now()
        self._store.add_session(_token_hash(token), now, now + SESSION_LENGTH)
        return token

    def is_logged_in(self, token: str | None) -> bool:
        return bool(token) and self._store.has_session(_token_hash(token or ""), self._now())

    def logout(self, token: str) -> None:
        self._store.remove_session(_token_hash(token))

    def change_password(self, current: str, new: str, address: str) -> str:
        """Change the password, log out every device, and return a new session's token."""
        self._check_password(current, address)
        self._store.save_password_hash(hash_password(new))
        return self.start_session()

    def _check_password(self, password: str, address: str) -> None:
        with self._lock:
            self._limiter.check(address)
            stored = self._store.password_hash()
            if stored is None or not verify_password(password, stored):
                self._limiter.failed(address)
                raise WrongPasswordError


def csrf_token(session_token: str) -> str:
    """Return the value that must accompany every change made with a session.

    Other sites can make a browser send its cookie, but cannot read this.
    """
    return hmac.new(session_token.encode(), b"csrf", hashlib.sha256).hexdigest()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    limit = 2 * 128 * n * r
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=limit, dklen=32)


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode()
