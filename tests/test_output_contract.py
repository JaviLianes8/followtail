"""Command status is determined by the output operation, not by an unrelated errno."""

from __future__ import annotations

import errno
import io
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import followtail
from followtail._output import OutputError, flush_output, output_status, write_output

PKG = str(Path(followtail.__file__).resolve().parents[1])
START = "import sys;sys.path.insert(0,sys.argv.pop(1));from followtail._cli import main;"
EXIT = "raise SystemExit(main())"


class Failing(io.StringIO):
    def write(self, text: str) -> int:
        raise OSError(errno.ENOSPC, "synthetic output")

    def flush(self) -> None:
        raise OSError(errno.EINVAL, "synthetic output")


def test_genuine_output_failure_has_a_single_diagnostic(capsys: pytest.CaptureFixture[str]) -> None:
    stream = Failing()
    operations: tuple[Callable[[], None], ...] = (
        lambda: write_output(stream, "sample"),
        lambda: flush_output(stream),
    )
    for operation in operations:
        with pytest.raises(OutputError) as failure:
            operation()
        assert output_status(failure.value) == 1
        assert capsys.readouterr().err.count("cannot write output") == 1


@pytest.mark.parametrize("mode", ["--help", "--version", "fixture"])
@pytest.mark.parametrize("unbuffered", [False, True])
def test_real_closed_reader_is_quiet(tmp_path: Path, mode: str, unbuffered: bool) -> None:
    (tmp_path / "fixture").write_bytes(b"sample\n")
    reader, writer = os.pipe()
    os.close(reader)
    try:
        argv = [
            sys.executable,
            *(["-u"] if unbuffered else []),
            "-I",
            "-c",
            START + EXIT,
            PKG,
            mode,
        ]
        run = subprocess.run(argv, cwd=tmp_path, stdout=writer, stderr=subprocess.PIPE, timeout=15)
    finally:
        os.close(writer)
    assert (run.returncode, run.stderr) == (0, b"")


@pytest.mark.skipif(sys.platform != "linux", reason="requires POSIX process file size limits")
@pytest.mark.parametrize("mode", ["--help", "--version", "fixture"])
@pytest.mark.parametrize("unbuffered", [False, True])
def test_real_output_limit_does_not_retry_at_exit(
    tmp_path: Path, mode: str, unbuffered: bool
) -> None:
    (tmp_path / "fixture").write_bytes(b"sample\n")
    cap = "import resource,signal;signal.signal(signal.SIGXFSZ,signal.SIG_IGN);"
    cap += "resource.setrlimit(resource.RLIMIT_FSIZE,(0,0));"
    argv = [
        sys.executable,
        *(["-u"] if unbuffered else []),
        "-I",
        "-c",
        START + cap + EXIT,
        PKG,
        mode,
    ]
    with (tmp_path / "output").open("wb") as stream:
        run = subprocess.run(argv, cwd=tmp_path, stdout=stream, stderr=subprocess.PIPE, timeout=15)
    assert run.returncode == 1
    assert len(run.stderr.splitlines()) == 1 and b"cannot write output" in run.stderr


@pytest.mark.parametrize("mode", ["missing", "--unrecognized"])
@pytest.mark.parametrize("unbuffered", [False, True])
def test_closed_stderr_does_not_change_error_exit(
    tmp_path: Path, mode: str, unbuffered: bool
) -> None:
    reader, writer = os.pipe()
    os.close(reader)
    try:
        args = ["fixture"] if mode == "missing" else [mode, "fixture"]
        argv = [
            sys.executable,
            *(["-u"] if unbuffered else []),
            "-I",
            "-c",
            START + EXIT,
            PKG,
            *args,
        ]
        run = subprocess.run(argv, cwd=tmp_path, stderr=writer, stdout=subprocess.PIPE, timeout=15)
    finally:
        os.close(writer)
    assert (run.returncode, run.stdout) == (1, b"")


@pytest.mark.parametrize("closed_wrapper", [False, True])
@pytest.mark.parametrize(
    ("stream", "mode"),
    [
        ("stdout", "--help"),
        ("stdout", "--version"),
        ("stdout", "fixture"),
        ("stderr", "--unrecognized"),
        ("stderr", "missing"),
    ],
)
def test_unavailable_stream_does_not_fall_back(
    tmp_path: Path, closed_wrapper: bool, stream: str, mode: str
) -> None:
    (tmp_path / "fixture").write_bytes(b"sample\n")
    setup = f"sys.{stream}.close();" if closed_wrapper else f"sys.{stream}=None;"
    args = (
        [mode, "fixture"]
        if mode.startswith("--") and mode not in ("--version", "--help")
        else [mode]
    )
    argv = [sys.executable, "-I", "-c", START + setup + EXIT, PKG, *args]
    run = subprocess.run(argv, cwd=tmp_path, capture_output=True, timeout=15)
    assert (run.returncode, run.stdout) == (1, b"")
    assert b"Traceback" not in run.stderr
    if stream == "stderr":
        assert run.stderr == b""


@pytest.mark.parametrize(("opts", "status"), [([], 1), (["-F", "--timeout", "0"], 0)])
@pytest.mark.parametrize("filename", ["x/" * 1000 + "not-shown", "missing\nother"])
def test_missing_path_diagnostic_is_bounded_and_one_line(
    tmp_path: Path, opts: list[str], status: int, filename: str
) -> None:
    argv = [sys.executable, "-I", "-c", START + EXIT, PKG, *opts, filename]
    run = subprocess.run(argv, cwd=tmp_path, capture_output=True, timeout=15)
    if os.name == "nt" and "\n" in filename and opts:
        assert (run.returncode, run.stdout) == (1, b"")
        assert b"missing\nother" not in run.stderr and len(run.stderr.splitlines()) == 1
        return
    assert (run.returncode, run.stdout) == (status, b"")
    assert b"cannot open" in run.stderr
    assert b"not-shown" not in run.stderr and len(run.stderr) < 280
    assert len(run.stderr.splitlines()) == 1
    if "\n" in filename:
        assert b"missing\\nother" in run.stderr
