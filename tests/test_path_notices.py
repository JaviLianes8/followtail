"""Keep path notices useful without echoing long arguments."""

from __future__ import annotations

import errno
from pathlib import Path

import pytest

from followtail import _clirun
from followtail._cli import main


def test_printable_unicode_path_is_not_escaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["café.txt"]) == 1
    output = capsys.readouterr()
    assert not output.out
    assert "café.txt" in output.err and len(output.err.splitlines()) == 1


def test_truncation_notice_abbreviates_a_real_operand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    path = Path("sampledir" + "d" * 56, "inner" + "e" * 55, "fixture-end-marker.txt")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"first line\nsecond line\n")
    now = 0.0

    def sleep(seconds: float) -> None:
        nonlocal now
        if not now:
            path.write_bytes(b"after\n")
        now += seconds

    monkeypatch.setattr(_clirun, "_clock", lambda: now)
    monkeypatch.setattr(_clirun, "_sleep", sleep)
    assert main(["-F", "-s", "1", "--timeout", "3", path.as_posix()]) == 0
    output = capsys.readouterr()
    assert output.out == "first line\nsecond line\nafter\n"
    assert "fixture-end-marker" not in output.err
    assert "...: file truncated" in output.err and len(output.err.splitlines()) == 1


def test_open_error_without_strerror_never_prints_filename_repr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    filename = "synthetic-dir/" * 25 + "fixture-end-marker.txt"

    def fail(path: str, *args: object) -> None:
        assert path == filename
        raise OSError(errno.EIO, None, path)

    monkeypatch.setattr(_clirun, "_lines_of", fail)
    assert main([filename]) == 1
    output = capsys.readouterr()
    assert not output.out
    assert "fixture-end-marker" not in output.err
    assert "input unavailable" in output.err and len(output.err.splitlines()) == 1
