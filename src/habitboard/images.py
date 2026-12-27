"""Checks uploaded pictures and strips everything but the picture itself."""

import zlib

MAX_BYTES = 300_000
MAX_SIDE = 512

_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_KEEP = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}


class BadImageError(ValueError):
    """The upload is not a small PNG picture."""


def clean_png(data: bytes) -> bytes:
    """Return the PNG without metadata such as location, or raise BadImageError.

    The admin page makes the PNG from whatever picture was chosen, so other formats never need
    reading here.
    """
    if len(data) > MAX_BYTES:
        raise BadImageError("the picture is too large")
    if not data.startswith(_SIGNATURE):
        raise BadImageError("the picture must be a PNG")
    result = [_SIGNATURE]
    kinds: list[bytes] = []
    position = len(_SIGNATURE)
    while not kinds or kinds[-1] != b"IEND":
        size = int.from_bytes(data[position : position + 4])
        end = position + 12 + size
        kind = data[position + 4 : position + 8]
        body = data[position + 4 : end - 4]
        if end > len(data) or zlib.crc32(body) != int.from_bytes(data[end - 4 : end]):
            raise BadImageError("the picture is damaged")
        if not kinds:
            _check_size(kind, body)
        kinds.append(kind)
        if kind in _KEEP:
            result.append(data[position:end])
        position = end
    if b"IDAT" not in kinds:
        raise BadImageError("the picture is empty")
    return b"".join(result)


def _check_size(kind: bytes, body: bytes) -> None:
    if kind != b"IHDR" or len(body) != 17:
        raise BadImageError("the picture is damaged")
    width, height = int.from_bytes(body[4:8]), int.from_bytes(body[8:12])
    if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
        raise BadImageError(f"the picture must be at most {MAX_SIDE} pixels wide and high")
