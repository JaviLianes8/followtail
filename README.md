# followtail

[![Lianes8 Certified](https://lianes8studio.com/certified/lianes8-certified-badge.svg)](https://lianes8studio.com/certified)

Follow a growing text file like `tail -F`, surviving log rotation, yielding new complete
lines. Typed, zero dependencies, sync and async, with a command line tool.

The API reads ordinary, seekable files, not stdin or named pipes.

## Install

```
pip install followtail
```

## Usage

The first example creates its own sample. The others read an existing `app.log`
and stop after an idle poll so you can run them at a prompt. Omit `max_idle`
when you want to keep waiting for more lines.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from followtail import follow

with TemporaryDirectory() as work:
    path = Path(work) / "sample.log"
    path.write_text("starting\nready\n", encoding="utf-8")
    print(list(follow(path, from_start=True, max_idle=1)))  # ['starting', 'ready']
```

`follow` yields a line only once its newline has arrived, so a half written record is
held until it is complete. It keeps one descriptor open and checks the name on every
poll. Changes visible at the next poll are handled as follows:

- **create** (rename, then a new file under the name): the old file is read to its
  end first, then the new one from its first byte. Nothing appended just before the
  rotation is lost while the old descriptor is still being drained.
- **copytruncate** (the file is copied, then truncated in place): the shrink is
  detected and reading resumes from the start.
- **deletion and recreation**: the follower waits for the name to come back, then
  reads the new file from its first byte.

```python
import threading
from followtail import follow

stop = threading.Event()
for line in follow("app.log", lines=10, timeout=60, stop=stop, max_idle=1):
    print(line)
```

### Events and several files

```python
from followtail import Line, Rotated, Truncated, follow_events

for event in follow_events(["api.log", "worker.log"], lines=0, max_idle=1):
    match event:
        case Line(path, text):
            print(f"{path}: {text}")
        case Rotated(path) | Truncated(path):
            print(f"{path} changed")
```

Events are `Line`, `Truncated`, `Rotated`, `Missing` and `Appeared`; each carries the
path it belongs to. `Missing.reason` says why a path cannot be read (`No such file or
directory`, `Permission denied`, `Is a directory`), and `Line.complete` is `False` for
a fragment: a line cut short by a rotation, a `max_line` cut or `partial="flush"`.

### Async

```python
import asyncio
from followtail import afollow


async def latest():
    return [line async for line in afollow("app.log", lines=10, max_idle=1)]


print(asyncio.run(latest()))
```

To release the file promptly when leaving the loop early, wrap it in
`contextlib.aclosing(afollow(...))`.

### Your own loop

`Follower` does one non-blocking step per `poll()`, for GUI timers, selectors or tests:

```python
from followtail import Follower

with Follower("app.log", lines=10) as follower:
    for event in follower.poll():
        print(event)
```

### Options

All keyword only, shared by `follow`, `follow_events`, `afollow`, `afollow_events`:

| Option | Default | Meaning |
| --- | --- | --- |
| `poll` | `0.5` | seconds to wait after a poll that found nothing |
| `by` | `"name"` | `"name"` follows the path (`tail -F`), `"descriptor"` the file first opened (`tail -f`) |
| `retry` | `True` | keep waiting for a missing file; `False` drops it |
| `from_start` | `False` | read existing content first |
| `lines` | `None` | start this many lines before the end (`tail -n`) |
| `partial` | `"wait"` | `"flush"` also emits a fragment left unterminated for a whole poll |
| `encoding`, `errors` | `"utf-8"`, `"strict"` | decoding; use `errors="replace"` for untrusted logs |
| `max_line` | `None` | cut longer lines into fragments of at most this many bytes (at least 4) |
| `max_idle`, `stop`, `timeout` | `None` | ways to end the iteration |
| `sleep`, `clock` | stdlib | injectable for tests |

Lines come without their newline; one trailing carriage return (CRLF files) is removed.
`follow` yields fragments as plain text too; `follow_events` tells them apart.
`read_last_lines(path, n)` returns the last lines of a file without following it.

## Command line

```
followtail -n 5 app.log              print the last 5 lines and exit
followtail -F /var/log/app.log       follow by name, across rotation and deletion
followtail -n 50 -F app.log          the last 50 lines, then follow
followtail -n +1 -f build.log        the whole file, then follow the open file
followtail --follow=name --retry x   same as -F (the value is attached with =)
followtail -F a.log b.log            several files, with ==> name <== headers
followtail -F app.log --timeout 60   stop following after a minute
```

The CLI supports a subset of GNU options. Put options before or after the group of
filenames, not between two filenames. Output and notices on stderr follow GNU `tail` (`file
truncated`, `has been replaced;  following new file`, `has become inaccessible`, `has
appeared`, directories reported and skipped). A line still being written is shown once
it has been idle for one interval, as `tail` shows it at once; `--partial wait` prints
only complete lines. Usage or unrecovered errors return 1, and Ctrl+C returns 130. Retrying until
a timeout can return 0 after warnings. A closed pipe
(`| head`) ends it quietly.

## Windows

followtail opens files with `FILE_SHARE_DELETE`, so the writer can still rename, delete
or truncate a file while it is followed (a reader using the built-in `open()` would
block that). Two limits come from Windows itself: a writer that holds its log open with
the built-in `open()` cannot be renamed under it (use copytruncate, or reopen the log
after rotating), and replacing the followed name in one step (`os.replace` onto it)
fails while it is open; rename the old file away, then create the new one. On file
systems without POSIX delete semantics (FAT, some network shares) a deleted file keeps
its name until followtail lets go of it at its next poll, so a writer recreating it in
that instant may fail once.

## Why

Use GNU `tail` when you only need terminal output. Use followtail to receive
typed rotation and line events in Python without launching a process. The test
suite compares GNU polling and inotify output against the same append, truncate
and rename scenarios. Neither tool can reconstruct data lost between polls.

More recipes and the exact semantics: [Guide](https://github.com/JaviLianes8/followtail/blob/main/GUIDE.md).
[Changelog](https://github.com/JaviLianes8/followtail/blob/main/CHANGELOG.md).

## License

MIT. See [LICENSE](https://github.com/JaviLianes8/followtail/blob/main/LICENSE).

## Links

- Website: https://lianes8studio.com
- GitHub: https://github.com/JaviLianes8
- LinkedIn: https://www.linkedin.com/in/jlianes/
