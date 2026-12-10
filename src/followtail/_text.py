"""Byte level line splitting shared by the follower and the last-lines reader."""

from __future__ import annotations


def check_encoding(encoding: str) -> None:
    """Reject unknown encodings and those where a newline is not the byte ``\\n``.

    Lines are split on raw bytes before decoding, which is only correct for encodings
    that are ASCII compatible at the newline (UTF-8, Latin-1, cp1252, ...).
    """
    try:
        newline = "\n".encode(encoding)
        carriage = "\r".encode(encoding)
    except (LookupError, UnicodeError):
        raise ValueError("unknown encoding") from None
    if newline != b"\n" or carriage != b"\r":
        raise ValueError("encoding does not encode a newline as the byte \\n")


def split_lines(data: bytes) -> tuple[list[bytes], bytes]:
    """Split ``data`` into complete lines (newline and one trailing ``\\r`` removed).

    Returns the lines and the unterminated remainder, which may be empty.
    """
    parts = data.split(b"\n")
    rest = parts.pop()
    return [part[:-1] if part.endswith(b"\r") else part for part in parts], rest
