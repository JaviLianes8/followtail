"""Keep stdout failures separate from filesystem and stderr failures."""

from __future__ import annotations

import errno
import io
import os
import stat
import sys
from typing import TextIO


class OutputError(Exception):
    def __init__(self, stream: TextIO, error: OSError) -> None:
        self.stream = stream
        self.error = error


def write_output(stream: TextIO, text: str) -> None:
    try:
        stream.write(text)
    except OSError as exc:
        raise OutputError(stream, exc) from exc


def flush_output(stream: TextIO) -> None:
    try:
        stream.flush()
    except OSError as exc:
        raise OutputError(stream, exc) from exc


def output_status(failure: OutputError) -> int:
    stream, error = failure.stream, failure.error
    fd: int | None = None
    try:
        fd = stream.fileno()
        mode = os.fstat(fd).st_mode
    except (AttributeError, OSError, ValueError):
        mode = 0
    closed = isinstance(error, BrokenPipeError) or error.errno == errno.EPIPE
    closed |= os.name == "nt" and error.errno == errno.EINVAL and stat.S_ISFIFO(mode)
    standard = (fd == 1 and stream is sys.stdout) or (fd == 2 and stream is sys.stderr)
    if fd is not None and standard and isinstance(stream, io.TextIOWrapper):
        # Buffered text must not retry the failed write when Python shuts down.
        try:
            with open(os.devnull, "wb", buffering=0) as sink:
                os.dup2(sink.fileno(), fd)
        except OSError:
            pass
    if stream is sys.stderr:
        return 1
    if closed:
        return 0
    detail = os.strerror(error.errno) if error.errno else "write failed"
    if sys.stderr is None or sys.stderr.closed:
        return 1
    write_output(sys.stderr, f"followtail: cannot write output: {detail}\n")
    flush_output(sys.stderr)
    return 1
