"""Command line: print the end of files and follow them, like GNU ``tail -f`` / ``-F``."""

from __future__ import annotations

import argparse
import codecs
import io
import sys
import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING, NoReturn, TextIO, cast

if TYPE_CHECKING:
    from _typeshed import SupportsWrite

from . import _clirun
from ._cliout import PROG, Printer, warn
from ._follow import DEFAULT_POLL
from ._output import OutputError, flush_output, output_status, write_output
from ._text import check_encoding

__all__ = ["build_parser", "main"]

_EXAMPLES = """\
examples:
  followtail -n 5 app.log              print the last 5 lines and exit
  followtail -F /var/log/app.log       follow by name, across rotation and deletion
  followtail -n 50 -F app.log          the last 50 lines, then follow
  followtail -n +1 -f build.log        the whole file, then follow the open file
  followtail --follow=name --retry x   same as -F
  followtail -F a.log b.log            several files, with ==> name <== headers
  followtail -F app.log --timeout 60   stop following after a minute

-f follows the file first opened even if it is renamed or deleted (descriptor);
-F follows the name: after a rename and recreate it reads the old file to its end and
continues with the new one, and it waits for a missing file to appear. Both detect
truncation (logrotate copytruncate). Notices go to stderr; usage or unrecovered
errors return 1, but a retry timeout can return 0 after warnings.
Ctrl+C returns 130.
"""


class _Parser(argparse.ArgumentParser):
    def _print_message(self, message: str, file: SupportsWrite[str] | None = None) -> None:
        if message and file is not None and (file is sys.stdout or file is sys.stderr):
            write_output(cast(TextIO, file), message)
            flush_output(cast(TextIO, file))
        else:
            super()._print_message(message, file)

    def error(self, message: str) -> NoReturn:
        if sys.stderr is None or sys.stderr.closed:
            self.exit(1)
        self.print_usage(sys.stderr)
        category = (
            "unknown error handler" if message == "unknown error handler" else "invalid arguments"
        )
        self.exit(1, f"{self.prog}: {category}; see --help\n")


def _count(text: str) -> tuple[bool, int]:
    """Parse ``-n``: ``N`` or ``-N`` for the last N lines, ``+N`` to start at line N."""
    digits = text[1:] if text[:1] in "+-" else text
    if len(digits) > 1024 or not digits.isascii() or not digits.isdecimal():
        raise argparse.ArgumentTypeError("invalid number of lines")
    return text.startswith("+"), int(digits)


def _seconds(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    if not 0 <= value <= threading.TIMEOUT_MAX:
        raise argparse.ArgumentTypeError("invalid number of seconds")
    return value


def build_parser() -> argparse.ArgumentParser:
    """The argument parser, exposed for documentation and tests."""
    from . import __version__

    parser = _Parser(
        prog=PROG,
        description="Print the last lines of each FILE; with -f or -F keep printing "
        "lines as they are appended, surviving log rotation.",
        epilog=_EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add = parser.add_argument
    add("files", metavar="FILE", nargs="+", help="file to read")
    add("--version", action="version", version=f"%(prog)s {__version__}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("-f", dest="follow", action="store_const", const="descriptor",
                      help="follow the open file (same as --follow=descriptor)")  # fmt: skip
    mode.add_argument("-F", dest="follow", action="store_const", const="name-retry",
                      help="same as --follow=name --retry")  # fmt: skip
    mode.add_argument("--follow", dest="follow", action="store_const", const="descriptor",
                      help="--follow[=name|descriptor]: follow by name, or by descriptor "
                      "(the default); the value must be attached with =")  # fmt: skip
    mode.add_argument("--follow-how", dest="follow", choices=["name", "descriptor"],
                      help=argparse.SUPPRESS)  # fmt: skip
    add("--retry", action="store_true", help="keep trying to open a file that is missing")
    add("-n", "--lines", type=_count, default=(False, 10), metavar="[+]N",
        help="print the last N lines (default 10); +N starts at line N")  # fmt: skip
    add("-s", "--sleep-interval", type=_seconds, default=DEFAULT_POLL, metavar="SECONDS",
        help=f"seconds between checks while idle (default {DEFAULT_POLL})")  # fmt: skip
    add("--timeout", type=_seconds, metavar="SECONDS", help="stop following after SECONDS")
    add("--partial", choices=["flush", "wait"], default="flush",
        help="flush (default, like GNU tail): print a line still being written once it "
        "has been idle for one interval; wait: print only complete lines")  # fmt: skip
    add("--encoding", default="utf-8", help="text encoding (default utf-8)")
    add("--errors", default="replace", help="decode error handler (default replace)")
    quiet = parser.add_mutually_exclusive_group()
    quiet.add_argument("-q", "--quiet", action="store_true", help="never print headers")
    quiet.add_argument("-v", "--verbose", action="store_true", help="always print headers")
    return parser


def _gnu_style(argv: list[str]) -> list[str]:
    """Map ``--follow=HOW`` (an optional value, attached as in GNU) to a hidden option."""
    result: list[str] = []
    for index, token in enumerate(argv):
        if token == "--":
            return result + argv[index:]
        result.append("--follow-how=" + token[9:] if token.startswith("--follow=") else token)
    return result


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(_gnu_style(argv))
    try:
        check_encoding(args.encoding)
        codecs.lookup_error(args.errors)
    except (ValueError, LookupError) as exc:
        parser.error(str(exc) if isinstance(exc, ValueError) else "unknown error handler")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line tool and return its exit status (0 ok, 1 on any error)."""
    if sys.stdout is None or sys.stdout.closed:
        if sys.stderr is not None and not sys.stderr.closed:
            try:
                warn("cannot write output: stdout is unavailable")
            except OutputError as exc:
                return output_status(exc)
        return 1
    try:
        try:
            return _main(argv)
        except OutputError as exc:
            return output_status(exc)
    except OutputError as exc:
        # A diagnostic can fail while reporting a stdout error.
        return output_status(exc)


def _main(argv: Sequence[str] | None) -> int:
    args = _parse(list(sys.argv[1:] if argv is None else argv))
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper) and not stream.closed:
            stream.reconfigure(errors="backslashreplace")
    printer = Printer(args.verbose or (len(args.files) > 1 and not args.quiet))
    try:
        run = _clirun.follow if args.follow else _clirun.print_once
        status = run(args, printer)
        printer.flush()
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        warn(f"error: {exc.strerror or 'input unavailable'}")
        return 1
    except (ValueError, UnicodeDecodeError) as exc:
        warn(f"error: {exc}")
        return 1
    return status


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
