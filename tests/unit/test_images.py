import zlib

import pytest

from habitboard.images import BadImageError, clean_png

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind: bytes, data: bytes = b"") -> bytes:
    crc = zlib.crc32(kind + data).to_bytes(4)
    return len(data).to_bytes(4) + kind + data + crc


def header(width: int = 1, height: int = 1) -> bytes:
    return chunk(b"IHDR", width.to_bytes(4) + height.to_bytes(4) + bytes([8, 0, 0, 0, 0]))


PIXELS = chunk(b"IDAT", zlib.compress(b"\0\0"))
END = chunk(b"IEND")
PNG = SIGNATURE + header() + PIXELS + END


def test_metadata_and_anything_after_the_picture_is_removed() -> None:
    extras = chunk(b"eXIf", b"GPS") + chunk(b"tEXt", b"Comment\0home")
    data = SIGNATURE + header() + extras + PIXELS + END + b"<script>"

    assert clean_png(data) == PNG


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<svg></svg>",
        b"\xff\xd8\xff\xe0 a JPEG",
        PNG[:-6],
        PNG.replace(b"IDAT", b"IDAx"),
        SIGNATURE + END,
        SIGNATURE + header() + END,
        SIGNATURE + header(5000, 1) + PIXELS + END,
        SIGNATURE + header(0, 1) + PIXELS + END,
        PNG + bytes(300_000),
    ],
)
def test_other_files_are_refused(data: bytes) -> None:
    with pytest.raises(BadImageError):
        clean_png(data)
