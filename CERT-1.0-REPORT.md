# followtail 1.0.0 certification report

Reviewed revision: `f41f2200ccce73622a0d880dc11063f5aa38c75c`. This report is not shipped in either distribution.

## Final scorecard

| Item | Result | Evidence |
| --- | --- | --- |
| 1 | PASS | Fifteen exports and twelve inspectable callable signatures match PyPI 0.2.0. Tested ordinary synchronous, asynchronous and CLI outputs; intentional changes are in the changelog. |
| 2 | PASS | All fifteen names resolve from the package; examples use public imports. |
| 3 | PASS | Ten README and guide recipes, an example for exported types and the default poll interval, and module doctests ran. |
| 4 | PASS | Strict mypy passed and the wheel includes the typing marker. |
| 5 | PASS | Documented typed API errors and bounded CLI diagnostics. The CLI preserves status when a diagnostic stream is unavailable. |
| 6 | PASS | API contract tests cover counts, line endings, fragments, multiple files, rotation, stop conditions and error ordering. |
| 7 | PASS | A pinned GNU manual and direct comparisons against GNU tail 9.7 in polling and inotify modes; 207 and 16 output lines match in the two scenarios. This does not imply that followtail uses inotify. |
| 8 | PASS | Fresh wheel installation and in-place upgrade from public PyPI 0.2.0 on Windows 3.13.17; independent Windows 3.14.6 checks against the byte-identical wheel. API, both launchers and pip check passed. |
| 9 | PASS | Temporary-file stress and portability cases covered UTF-8/CRLF, bounded reads, file rotation, closed readers, unavailable descriptors and a full output device. |
| 10 | PASS | Eight Windows interpreters and Ubuntu 3.14.4 covered by the full package checks and the exact three-test delta on the identical wheel; two full runs repeated on the final revision. |
| 11 | PASS | Strict Twine passed on wheel and sdist; README and guide describe usage, scope and compatibility. |
| 12 | PASS | The dated 1.0.0 changelog records deliberate behavior and diagnostic changes. |
| 13 | PASS | Version 1.0.0, Production/Stable, Python 3.10 through 3.14, MIT metadata and no runtime dependencies. |
| 14 | PASS | All 22 wheel and 47 sdist entries inspected; RECORD, license, typing marker and console entry point verified. |
| 15 | PASS | Ruff format and lint, strict mypy and pytest passed on the reviewed release. |
| 16 | PASS | A separate reviewer checked the candidate and five independent reviews, both archives, baseline upgrade, interpreter matrix and both mutation rounds. |
| 17 | Ready | Release branch derives from main. Merge and registry verification are recorded separately. |
| 18 | PASS | Thirteen author mutations were detected on the unchanged implementation, and three scoped replays were detected by the new tests. The independent final round detected twenty-four mutations. Each patch was restored. |
| 19 | PASS | Five independent reviewers converged on the final candidate. |

## Interpreter results

The preceding wheel is byte-for-byte identical to the final one; the only source-distribution change is the three regression tests in `tests/test_path_notices.py`. All previous tests and runtime code are unchanged. The full matrix against that wheel passed 182 tests with nine POSIX-only skips on each Windows Python (3.10.19, 3.11.9, Blender 3.11.11, 3.12.12, 3.13.2, 3.13.17, 3.14.2 and free-threaded 3.14.2t), and 188 with three Windows-only skips on Ubuntu 3.14.4. All three new tests passed on every interpreter. Complete runs of this final revision gave 185 passed and nine skips on Windows 3.13.17 and 191 passed and three skips on Ubuntu 3.14.4.

## Distribution and upgrade

The baseline PyPI 0.2.0 wheel had SHA-256 `e017f4fdd04c39a947633aed421524d8f0d896bfa378bd1fead68ad2f2e295e3`. The audited 1.0.0 wheel had SHA-256 `d0b29a18d90d22840c5fcc03c0f6f05258ce710d64d9775fa4f6f535fa2c68bc`; the sdist SHA-256 was `fba201bcfa61332de947dd71eb1e2c0374356a7444112cdf99778fc00f372625`.

## Independent reviews

- A, Public API and docs: baseline compatibility, exact examples and supported GNU option positions; 34 focused tests passed on the final revision.
- B, References: the GNU reference hash and two GNU 9.7 scenarios passed in both modes. Diagnostics matched after normalizing the command name.
- C, CLI and portability: real closed stdout and stderr readers in Windows and Ubuntu, unavailable descriptors and full-device handling.
- D, Distribution: every archive member inspected. The independently tested wheel was byte-identical; the sdist's only change was the three final regression tests.
- E, Mutation: twenty-four changes detected. The final regression tests protect a printable Unicode filename, the bounded truncation warning and the fixed message for an input failure without an error string. The original bytes and clean checkout were verified after every mutation.