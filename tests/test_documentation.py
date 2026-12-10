"""Execute the published examples in a directory of synthetic files."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Coroutine
from pathlib import Path
from queue import Queue
from typing import cast

import pytest

from followtail import Event, Line

ROOT = Path(__file__).resolve().parents[1]


def examples(name: str) -> list[str]:
    return re.findall(r"(?ms)^```python\n(.*?)^```$", (ROOT / name).read_text("utf-8"))


def test_readme_examples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("app.log", "api.log", "worker.log"):
        (tmp_path / name).write_bytes(b"ready\n")
    code = examples("README.md")
    assert len(code) == 5
    for block in code:
        exec(compile(block, "README.md", "exec"), {})


def test_guide_recipes(tmp_path: Path) -> None:
    path = tmp_path / "fixture"
    path.write_bytes(b"ready\n")
    namespace: dict[str, object] = {}
    blocks = examples("GUIDE.md")
    assert len(blocks) == 5
    for block in blocks:
        exec(compile(block, "GUIDE.md", "exec"), namespace)
    assert (
        cast(Callable[[Path, str, float], str], namespace["wait_for"])(path, "ready", 1) == "ready"
    )
    events = cast(Callable[[Path], Queue[Event]], namespace["snapshot"])(path)
    assert events.get_nowait() == Line(str(path), "ready") and events.empty()
    collect = cast(
        Callable[[list[Path]], Coroutine[None, None, list[tuple[str, str]]]], namespace["collect"]
    )
    assert asyncio.run(collect([path])) == [(str(path), "ready")]
    assert cast(Callable[[Path], list[Event]], namespace["current_events"])(path) == [
        Line(str(path), "ready")
    ]
    cast(Callable[[Path], None], namespace["test_reads_new_lines"])(tmp_path)
