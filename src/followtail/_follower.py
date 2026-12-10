"""The non-blocking core: a set of watched paths polled one step at a time."""

from __future__ import annotations

import codecs
import errno
import os
from collections.abc import Iterable
from types import TracebackType
from typing import Literal

from ._events import Event
from ._text import check_encoding
from ._watch import Start, Watch, WatchOptions

PathArg = str | os.PathLike[str]
Paths = PathArg | Iterable[PathArg]


def _as_paths(paths: Paths) -> list[str]:
    if isinstance(paths, (str, os.PathLike)):
        paths = [paths]
    result = [os.fspath(path) for path in paths]
    if any(not isinstance(path, str) or "\x00" in path for path in result):
        raise ValueError("paths must contain text filenames without a null character")
    if not result:
        raise ValueError("at least one path is required")
    return result


def _start(from_start: bool, lines: int | None) -> Start:
    if lines is None:
        return "start" if from_start else "end"
    if isinstance(lines, bool) or not isinstance(lines, int) or lines < 0:
        raise ValueError("lines must be a non-negative integer")
    if from_start:
        raise ValueError("pass either from_start or lines, not both")
    return lines


def _options(
    by: Literal["name", "descriptor"],
    retry: bool,
    partial: Literal["wait", "flush"],
    start: Start,
    encoding: str,
    errors: str,
    max_line: int | None,
) -> WatchOptions:
    if by not in ("name", "descriptor"):
        raise ValueError("by must be 'name' or 'descriptor'")
    if partial not in ("wait", "flush"):
        raise ValueError("partial must be 'wait' or 'flush'")
    if max_line is not None and (type(max_line) is not int or max_line < 4):
        # Four bytes is the longest UTF-8 character, so a cut always fits one whole.
        raise ValueError("max_line must be >= 4 and an integer")
    check_encoding(encoding)
    try:
        codecs.lookup_error(errors)
    except LookupError:
        raise ValueError("unknown error handler") from None
    return WatchOptions(by, retry, partial, start, encoding, errors, max_line)


class Follower:
    """Follow one or more files, one non-blocking :meth:`poll` at a time.

    This is the engine behind :func:`followtail.follow_events`, for callers that run
    their own loop (a GUI timer, a selector, a test). Each ``poll()`` reads what was
    appended since the previous call, checks for truncation and, when following by name,
    for rotation or deletion, and returns the resulting events in order.

    Arguments mean the same as in :func:`followtail.follow_events`. Use it as a context
    manager, or call :meth:`close`, to release the file descriptors it holds.

    >>> from pathlib import Path
    >>> from tempfile import TemporaryDirectory
    >>> with TemporaryDirectory() as work:
    ...     path = Path(work) / "sample.txt"
    ...     _ = path.write_bytes(b"one\\ntwo\\n")
    ...     with Follower(path, lines=1) as follower:
    ...         print(len(follower.poll()))
    1
    """

    def __init__(
        self,
        paths: Paths,
        *,
        by: Literal["name", "descriptor"] = "name",
        retry: bool = True,
        from_start: bool = False,
        lines: int | None = None,
        partial: Literal["wait", "flush"] = "wait",
        encoding: str = "utf-8",
        errors: str = "strict",
        max_line: int | None = None,
    ) -> None:
        names = _as_paths(paths)
        options = _options(
            by, retry, partial, _start(from_start, lines), encoding, errors, max_line
        )
        for name in names:
            if os.path.isdir(name):
                raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), name)
        self._watches = [Watch(name, options) for name in names]
        self._carried: list[Event] = []
        self._moved = False
        self._closed = False

    @property
    def paths(self) -> list[str]:
        """The followed paths, in the order given."""
        return [watch.path for watch in self._watches]

    @property
    def done(self) -> bool:
        """True once every path was dropped (only possible with ``retry=False``)."""
        return all(watch.dropped for watch in self._watches)

    @property
    def moved(self) -> bool:
        """True if the last :meth:`poll` read bytes or produced events."""
        return self._moved

    def poll(self) -> list[Event]:
        """Read every file once and return the new events, oldest first. Never blocks.

        Raises ``UnicodeDecodeError`` for an undecodable line when ``errors="strict"``.
        Only that line is lost: the events read before it are returned first by the
        next call, followed by everything after it.
        """
        if self._closed:
            raise ValueError("poll() on a closed Follower")
        events, self._carried = self._carried, []
        moved = False
        try:
            for watch in self._watches:
                moved = watch.poll(events) or moved
        except UnicodeDecodeError:
            self._carried, self._moved = events, True
            raise
        self._moved = moved or bool(events)
        return events

    def flush(self) -> list[Event]:
        """Return every buffered fragment as an incomplete line, emptying the buffers."""
        events, self._carried = self._carried, []
        try:
            for watch in self._watches:
                watch.flush(events)
        except UnicodeDecodeError:
            self._carried = events
            raise
        return events

    def _take_carried(self) -> list[Event]:
        """Events read before a ``UnicodeDecodeError`` and not yet returned."""
        events, self._carried = self._carried, []
        return events

    def close(self) -> None:
        """Close every held descriptor; later polls raise. Safe to call more than once."""
        self._closed = True
        for watch in self._watches:
            watch.close()

    def __enter__(self) -> Follower:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
