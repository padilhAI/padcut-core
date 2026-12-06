# Changelog

All notable changes to padcut-core. Dates are YYYY-MM-DD.

## Unreleased

- Fixed: the SVG timeline width was overwritten by the word ticks, so long plans were clipped ([#1](https://github.com/padilhAI/padcut-core/pull/1)).
- Added: `AGENTS.md` with setup, commands and a module map for AI coding agents.
- Added: commit message and pull request checks (hook in `.githooks/`, CI job `commits`), pull request template and monthly Dependabot updates for GitHub Actions.

## 0.1.0 (2026-11-29)

First tagged version, the edit-planning engine extracted from Pad Cut AI.

- Retake and repeated-phrase detection from a word-level ASR transcript; the last attempt is kept.
- Pause tightening with three presets and a clamped custom rule; every cut lands on a video frame and never overlaps a word.
- Emphasis punch-in (zoom) with smoothstep easing.
- Single-pass FFmpeg render: trim, concat, short audio fades at the cuts, zoom.
- CLI (`python -m padcut_core`) with an SVG timeline and a JSON plan as outputs.
- 26 tests and Ruff lint in CI on Python 3.10 to 3.12. No dependencies.
