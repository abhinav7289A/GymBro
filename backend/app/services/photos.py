"""Checks a photo without an image library: walks the JPEG, reads its size and drops hidden data such as GPS."""

import base64
import binascii

from app.errors import invalid_request

MAX_BYTES = 700_000
MAX_SIDE = 4096
SIZES = {0xC0, 0xC1, 0xC2}  # the frame headers browsers can show


def clean(encoded: str) -> tuple[bytes, int, int]:
    """Base64 in; the cleaned JPEG, its width and its height out."""
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise invalid_request("A photo isn't valid base64") from None
    if len(raw) > MAX_BYTES:
        raise invalid_request("A photo is too big")
    found = _walk(raw)
    if found is None:
        raise invalid_request("A photo isn't a valid JPEG")
    return found


def _walk(raw: bytes) -> tuple[bytes, int, int] | None:
    if raw[:2] != b"\xff\xd8":
        return None
    out, at, size, pixels = bytearray(raw[:2]), 2, None, False
    while at + 4 <= len(raw) or raw[at : at + 2] == b"\xff\xd9":
        if raw[at] != 0xFF:
            return None
        marker = raw[at + 1]
        if marker == 0xFF:  # padding
            at += 1
            continue
        if marker == 0xD9:  # the end; anything after it is dropped
            return (bytes(out + b"\xff\xd9"), *size) if size and pixels else None
        end = at + 2 + int.from_bytes(raw[at + 2 : at + 4], "big")
        if end < at + 4 or end > len(raw):
            return None
        part = raw[at:end]
        if marker in SIZES:
            if len(part) < 9:
                return None
            height, width = int.from_bytes(part[5:7], "big"), int.from_bytes(part[7:9], "big")
            if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
                return None
            size = (width, height)
        # Keep the basic header and the colour profile. Other app data and comments can hold a location.
        hidden = 0xE1 <= marker <= 0xEF or marker == 0xFE
        if not hidden or (marker == 0xE2 and part[4:15] == b"ICC_PROFILE"):
            out += part
        at = end
        if marker == 0xDA:  # pixels follow, up to the next real marker
            pixels = True
            start = at
            while True:
                at = raw.find(b"\xff", at)
                if at < 0 or at + 1 >= len(raw):
                    return None
                if raw[at + 1] == 0 or 0xD0 <= raw[at + 1] <= 0xD7:
                    at += 2
                    continue
                break
            out += raw[start:at]
    return None
