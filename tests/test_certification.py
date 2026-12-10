"""Public argument boundaries and repeatable binary-file comparisons."""

from __future__ import annotations

import asyncio
import doctest
import importlib
import random
from pathlib import Path

import pytest

from followtail import Follower, Line, Missing, afollow_events, follow, read_last_lines
from followtail._cli import main


@pytest.mark.parametrize(
    "module", ["_events", "_pace", "_async", "_follow", "_lastlines", "_follower"]
)
def test_public_docstrings_execute(module: str) -> None:
    result = doctest.testmod(importlib.import_module(f"followtail.{module}"))
    assert result.failed == 0 and result.attempted > 0


@pytest.mark.parametrize("count", [True, -3, 1.5, None])
def test_invalid_last_count_does_not_open_file(tmp_path: Path, count: object) -> None:
    with pytest.raises(ValueError, match="line count"):
        read_last_lines(tmp_path / "not-created", count)  # type: ignore[arg-type]


@pytest.mark.parametrize("number", [float("inf"), 10**400, -1.0, float("nan")])
def test_unusable_wait_rejected_before_iteration(tmp_path: Path, number: float) -> None:
    with pytest.raises(ValueError, match="platform wait"):
        follow(tmp_path / "not-created", poll=number)


@pytest.mark.parametrize(
    "word", ["--partial", "--follow", "--encoding", "--errors", "--unknown", "-n"]
)
def test_bad_arguments_do_not_echo_the_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], word: str
) -> None:
    mark = "synthetic-value" * 200
    option = [word + "=" + mark] if word != "-n" else ["-n", mark]
    with pytest.raises(SystemExit) as exc:
        main([*option, str(tmp_path / "not-created")])
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "synthetic-value" not in err and len(err) < 1200


@pytest.mark.parametrize("seed", [4, 17, 83, 91])
def test_suffix_and_fragments_match_the_generated_records(tmp_path: Path, seed: int) -> None:
    rng = random.Random(seed)
    path = tmp_path / "records"
    for _ in range(50):
        lines = [
            "".join(rng.choices("abcÃ©æ—¥ðŸ”·", k=rng.randrange(24)))
            for _ in range(rng.randrange(18))
        ]
        path.write_bytes(b"".join(line.encode() + rng.choice((b"\n", b"\r\n")) for line in lines))
        n = rng.randrange(20)
        assert read_last_lines(path, n) == (lines[-n:] if n else [])
        with Follower(path, from_start=True, max_line=rng.randrange(4, 15)) as watcher:
            events = watcher.poll()
        combined = ""
        actual: list[str] = []
        for event in events:
            assert isinstance(event, Line)
            combined += event.text
            if event.complete:
                actual.append(combined)
                combined = ""
        assert actual == lines and not combined


@pytest.mark.parametrize("data", [b"1234\r", b"12345678\r", "日a\r".encode()])
def test_final_carriage_return_respects_fragment_budget(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "fragment"
    path.write_bytes(data)
    with Follower(path, from_start=True, max_line=4) as watcher:
        events = [*watcher.poll(), *watcher.flush()]
    assert all(isinstance(e, Line) and not e.complete for e in events)
    payloads = [e.text.encode() for e in events if isinstance(e, Line)]
    assert b"".join(payloads) == data
    assert max(map(len, payloads)) <= 4


def test_crlf_removes_only_one_carriage_return(tmp_path: Path) -> None:
    path = tmp_path / "fixture"
    path.write_bytes(b"first\r\r\nsecond\r\n")
    assert read_last_lines(path, 2) == ["first\r", "second"]


def test_four_byte_utf8_character_moves_whole_to_next_fragment(tmp_path: Path) -> None:
    path = tmp_path / "fixture"
    path.write_bytes(b"x\xf0\x9f\x98\x80\n")
    with Follower(path, from_start=True, max_line=4) as follower:
        assert follower.poll() == [
            Line(str(path), "x", False),
            Line(str(path), "\U0001f600"),
        ]


def test_missing_operand_does_not_drop_live_operand(tmp_path: Path) -> None:
    path = tmp_path / "live"
    absent = tmp_path / "absent"
    path.write_bytes(b"first\n")
    with Follower([absent, path], from_start=True, retry=False) as follower:
        assert follower.poll() == [Missing(str(absent)), Line(str(path), "first")]
        assert not follower.done
        with path.open("ab") as writer:
            writer.write(b"second\n")
        assert follower.poll() == [Line(str(path), "second")]


def test_async_events_yield_valid_lines_before_strict_decode_error(tmp_path: Path) -> None:
    path = tmp_path / "fixture"
    path.write_bytes(b"first\nsecond\n\xff\n")

    async def consume() -> list[str]:
        seen: list[str] = []
        with pytest.raises(UnicodeDecodeError):
            async for event in afollow_events(path, from_start=True, max_idle=1, poll=0):
                if isinstance(event, Line):
                    seen.append(event.text)
        return seen

    assert asyncio.run(consume()) == ["first", "second"]


def test_text_iterator_yields_byte_limited_fragment(tmp_path: Path) -> None:
    path = tmp_path / "fixture"
    path.write_bytes(b"abcdmore\n")
    assert list(follow(path, from_start=True, max_line=4, max_idle=1, poll=0)) == ["abcd", "more"]
