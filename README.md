<h1><img src="docs/banner.png" alt="padcut-core: word-accurate edit planning for talking-head video. Word timestamps in, retakes dropped, pauses tightened, one FFmpeg pass out."></h1>

[![tests](https://github.com/padilhAI/padcut-core/actions/workflows/tests.yml/badge.svg)](https://github.com/padilhAI/padcut-core/actions/workflows/tests.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-FF7900) ![no dependencies](https://img.shields.io/badge/dependencies-none-9D9D9F)

**Word-accurate edit planning for talking-head video.** Give it a word-level transcript (Whisper-style) and it decides what to keep: it drops retakes ("the client doesn't… the client doesn't buy the product"), glued repeats and drawn-out sounds, tightens pauses, snaps every cut to a video frame and adds a gentle punch-in on emphasis. The plan renders in a single FFmpeg pass.

This is the editing engine of **[Pad Cut AI](https://github.com/padilhAI/pad-cut-ai-releases)**, a desktop app (macOS and Windows) I built that turns long videos into ready-to-post vertical clips. The app itself is private; this repository is the core logic, extracted so it can be read, run and tested on its own.

![What padcut-core does to the demo: the retake is struck out, pauses are tightened, 19.8 s becomes 12.9 s](docs/demo.gif)

![Edit plan for the demo: source vs. output timeline](docs/timeline.svg)

*Real run, not a mock-up: Portuguese speech with a deliberate retake, transcribed by Whisper large-v3-turbo, planned with `--retakes --rhythm dynamic`. 19.8 s → 12.9 s. Watch the [source](examples/demo/before.mp4?raw=true) and the [edited output](examples/demo/after.mp4?raw=true): the orange timecode shows source time, so you can see exactly where it jumps.*

## Why it exists

I edit video for a living (motion design, social and branded content). Cutting interviews into short clips is mostly the same three chores: find the restarts, kill the dead air, punch in on the strong lines. Transcript-based editors exist, but they tend to cut on fixed silence thresholds and happily slice a word in half when the timing is off. Here every decision is made on the gaps **between** ASR words, and when the gap isn't safe the tool keeps the speech intact.

## How it works

```mermaid
flowchart LR
    A[ASR words<br/>word, start, end, speaker] --> B[normalize_words<br/>validate timing]
    B --> C[find_retakes<br/>restarts, repeats, stutters]
    C --> D[build_spans<br/>cut pauses, snap to frames]
    D --> E[remap_words<br/>output timeline]
    E --> F[zoom.moments<br/>emphasis windows]
    D --> G[ffmpeg.filter_graph<br/>trim + concat + zoom]
    F --> G
    G --> H[one FFmpeg pass]
```

| Module | What it does |
|---|---|
| [`words.py`](padcut_core/words.py) | Validates ASR timestamps (finite, ordered, inside the media) and groups words into phrases. Broken timing raises instead of producing a bad cut. |
| [`spans.py`](padcut_core/spans.py) | **Retakes**: compares consecutive speech segments by prefix match and sequence similarity, keeps the *last* attempt, ignores emphasis ("no, no"), other speakers and restarts more than 8 s apart. **Pauses**: three presets plus a clamped custom rule; cuts land on frame boundaries and never overlap a word. If any retake has no safe edge, all retake cuts are dropped and the speech stays whole. |
| [`zoom.py`](padcut_core/zoom.py) | Picks punch-in moments (sentence after a pause, or an opening question/exclamation), spaces them ≥ 6 s apart and emits a per-frame FFmpeg `scale` expression with smoothstep easing. |
| [`ffmpeg.py`](padcut_core/ffmpeg.py) | Builds one `-filter_complex` graph: `trim`/`atrim` per span, 10 ms audio fades to avoid clicks at jump cuts, `concat`, then zoom. No intermediate files. |
| [`timeline.py`](padcut_core/timeline.py) | Renders the plan as the SVG above. |

## Run it

Python 3.10+, no dependencies. FFmpeg only for rendering.

```bash
git clone https://github.com/padilhAI/padcut-core && cd padcut-core

# plan only
python -m padcut_core examples/demo/transcript.json --retakes --rhythm dynamic

# plan + timeline + render
python -m padcut_core examples/demo/transcript.json --retakes --rhythm dynamic \
  --svg timeline.svg --json plan.json --render examples/demo/before.mp4 out.mp4
```

```
19.83 s -> 12.93 s, 4 spans
  - retake     3.52-5.30   O cliente não o compra.
  text: Bom dia! Hoje eu quero falar de preço. O cliente não o compra o produto, ele compra o resultado. ...
```

Input is `{"duration": 19.8, "words": [{"word": "Bom", "start": 0.0, "end": 0.24}, ...]}` or a bare list of words. Options: `--rhythm original|natural|dynamic`, `--retakes`, `--zoom off|soft|medium`, `--fps`, `--size WxH`, `--audio-only`.

The whole demo can be rebuilt offline with [`examples/demo/make_demo.sh`](examples/demo/make_demo.sh) (macOS `say` → mlx-whisper → padcut_core).

## Tests

```bash
python -m unittest -v
```

27 tests plus a `ruff` lint, run on every push for Python 3.10–3.12 (see [CI](.github/workflows/tests.yml)). They cover each retake rule and its false positives, frame-safe edges, custom pause clamping, the zoom curve values, and two real FFmpeg renders: output duration matches the plan, and a zoomed frame keeps its size with no black borders. Test speech is Brazilian Portuguese, the language the app was built for; the logic itself is language-agnostic.

## What I learned building it

- **ASR timestamps are messier than they look.** On the first demo take, Whisper glued words together with zero gap, so there was no safe place to cut and the tool (correctly) changed nothing. Deciding to refuse rather than guess shaped the whole design.
- **Conservative beats clever.** A missed retake costs a second of video; a clipped word ruins the clip. Every rule has a test for what it must *not* remove.
- **Render in one pass.** Building a single filter graph instead of exporting pieces and joining them made renders faster and removed a whole class of sync bugs.

## About

Paulo Padilha, video editor and AI automation developer from Belém, Brazil. I build the tools I edit with, in Python, FFmpeg and LLM APIs. Developer page: [padilhai.github.io/ppvfx-motion/en/dev](https://padilhai.github.io/ppvfx-motion/en/dev/) · Video portfolio: [/en/](https://padilhai.github.io/ppvfx-motion/en/)

I build with an AI pair-programmer (Claude Code). The product decisions, editing rules, test cases and validation on real footage are mine.

© 2026 Paulo Padilha. All rights reserved. The code is published for reading and evaluation; please get in touch before reusing it.
