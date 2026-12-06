# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Cursor and others) working in this repository. Humans are welcome to read it too.

## Try it with your agent

Paste this into your coding agent:

> Clone https://github.com/padilhAI/padcut-core, read its AGENTS.md, run the tests and the demo, then explain how it decides that a sentence is a retake and why it sometimes refuses to cut.

## What this is

`padcut-core` plans edits for talking-head video from a word-level ASR transcript: it removes retakes, glued repeats and drawn-out sounds, tightens pauses, snaps every cut to a video frame and adds emphasis zoom. The plan renders in a single FFmpeg pass. It is the editing engine of Pad Cut AI, a private desktop app; this repository holds the core logic only.

## Licence: read this before changing anything

The code is published for **reading and evaluation only** (see `LICENSE`). As an agent you may clone it, run it, run the tests, read it and explain it. Do not copy it into another project, package it or reuse parts of it without written permission from the author. To propose a change, open an issue first.

## Setup and commands

Python 3.10 or newer. **No runtime dependencies**: keep it that way. FFmpeg (with `ffprobe`) is needed only for rendering and for the two render tests, which are skipped when it is missing.

```bash
python -m unittest -v                     # 27 tests, under a second
ruff check .                              # CI pins ruff 0.6.9; config in pyproject.toml

# plan only (prints what was removed and the resulting text)
python -m padcut_core examples/demo/transcript.json --retakes --rhythm dynamic

# plan + JSON + SVG timeline + render
python -m padcut_core examples/demo/transcript.json --retakes --rhythm dynamic \
  --json plan.json --svg timeline.svg --render examples/demo/before.mp4 out.mp4
```

Expected first line of the plan-only run: `19.83 s -> 12.93 s, 4 spans`.

`examples/demo/make_demo.sh` rebuilds the demo from scratch. It needs macOS (`say`), `mlx-whisper` and FFmpeg, and it overwrites the files in `examples/demo/` and `docs/timeline.svg`.

CI (`.github/workflows/tests.yml`) runs ruff and the tests on Python 3.10, 3.11 and 3.12 on every push and pull request.

## Commits and pull requests

- Commit title: `type(scope): Summary` (types: feat, fix, refactor, perf, test, docs, chore, ci, build, deps, revert, style), at most 72 characters, no final period; then a blank line and a body saying **why**. Enable the check once per clone: `git config core.hooksPath .githooks`.
- One subject per pull request. The description follows `.github/pull_request_template.md` (Why / What changed / Verification, with the numbers you measured). CI checks both on every pull request.
- User-visible changes go under `## Unreleased` in `CHANGELOG.md`.

## Map

| File | Role |
|---|---|
| `padcut_core/words.py` | Validates ASR timestamps; groups words into phrases |
| `padcut_core/spans.py` | Retake detection (`find_retakes`), pause cutting (`build_spans`), the plan (`plan_spans`), output timing (`remap_words`) |
| `padcut_core/zoom.py` | Emphasis moments and the per-frame `scale` expression |
| `padcut_core/ffmpeg.py` | The single `-filter_complex` graph and the FFmpeg command |
| `padcut_core/timeline.py` | SVG timeline of a plan |
| `padcut_core/__main__.py` | Command line |
| `tests/` | `test_retakes.py`, `test_zoom.py`, `test_render.py` |

Input: `{"duration": 19.8, "words": [{"word": "Bom", "start": 0.0, "end": 0.24, "speaker": "A"}]}` or a bare list of words; `speaker` is optional. Output (`--json`): `duration`, `output_duration`, `fps`, `rhythm`, `spans`, `removed`, `zoom`, `text`.

## Rules the code must keep

These are the design, not details. A change that breaks one of them is a bug, even if the tests still pass.

1. **Cut only on gaps between words.** No cut may land inside a word. Every span edge is snapped to a frame and checked against the neighbouring words.
2. **Refuse instead of guessing.** Invalid, non-finite or out-of-order timestamps raise `ValueError`. A clip edge with no safe gap raises `ValueError`.
3. **All or nothing for retakes.** If any retake in a range has no safe edge, every retake cut is dropped and the speech is kept whole (`plan_spans`).
4. **Keep the last attempt.** A retake removes the earlier attempt, never the final one.
5. **Do not remove what a person meant to say.** Emphatic repetition ("no, no") is kept. Different speakers are never a retake. A restart more than 8 s later is not a retake (`RETAKE_MAX_GAP`). A word overlapping a gap (two people talking) makes that gap unsafe.
6. **One FFmpeg pass.** No intermediate files; 10 ms audio fades at each jump cut (`FADE` in `ffmpeg.py`).
7. **No runtime dependencies**, standard library only.

## When you change a rule

- Add a test for what the rule must **not** remove, not only for what it removes, as the existing tests do for emphasis, other speakers, distant restarts and missing safe gaps.
- The thresholds are named constants at the top of `spans.py` (`RHYTHMS`, `SILENCE_LIMITS`, `RETAKE_MAX_GAP`, `RETAKE_SEGMENT_GAP`, `RETAKE_EDGE_GAP`). Change them there, not inline.
- If the number of tests changes, update the count in `README.md` (section "Tests") and here.
- If the demo output changes, regenerate it with `make_demo.sh` and update the sample output in `README.md`.
- Test speech is Brazilian Portuguese; the logic is language-agnostic. Keep new test data in the same `{"word", "start", "end"}` shape.

## Style

`ruff` with line length 120 and target `py310` (rules in `pyproject.toml`). Docstrings explain why a rule exists, not only what it does. Keep the command line output short and human-readable.
