"""Command line: plan an edit from a word-level transcript, optionally render it.

    python -m padcut_core transcript.json --retakes --rhythm natural --zoom soft \
        --svg timeline.svg --json plan.json --render input.mp4 output.mp4
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import ffmpeg, timeline, zoom
from .spans import RHYTHMS, plan_spans, remap_words
from .words import normalize_words


def load(path, duration=None):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    raw = data['words'] if isinstance(data, dict) else data
    if isinstance(data, dict) and duration is None:
        duration = data.get('duration')
    if duration is None:
        duration = max(float(w['end']) for w in raw) + .5
    return normalize_words(raw, float(duration)), float(duration)


def plan(words, duration, fps=30, rhythm='natural', retakes=False, zoom_level='off', ranges=None):
    ranges = ranges or [(0, len(words) - 1)]
    spans, removed = plan_spans(ranges, words, fps, duration, rhythm, retake=retakes)
    out_words = remap_words(words, spans)
    out_len = sum(s['end'] - s['start'] for s in spans)
    amount = zoom.LEVELS.get(zoom_level)
    windows = zoom.moments(out_words, out_len) if amount else []
    return {'duration': round(duration, 3), 'output_duration': round(out_len, 3), 'fps': fps, 'rhythm': rhythm,
            'spans': [{k: round(v, 3) for k, v in s.items()} for s in spans], 'removed': removed,
            'zoom': {'level': zoom_level, 'windows': windows},
            'text': ' '.join(w['word'] for w in out_words)}


def main(argv=None):
    p = argparse.ArgumentParser(prog='padcut_core', description=__doc__.splitlines()[0])
    p.add_argument('transcript', help='JSON: {"duration", "words": [{"word","start","end"}]} or a bare word list')
    p.add_argument('--duration', type=float, help='media duration in seconds (if not in the JSON)')
    p.add_argument('--fps', type=float, default=30)
    p.add_argument('--rhythm', choices=sorted(RHYTHMS), default='natural')
    p.add_argument('--retakes', action='store_true', help='remove retakes, glued repeats and drawn-out sounds')
    p.add_argument('--zoom', choices=['off', *zoom.LEVELS], default='off')
    p.add_argument('--size', default='1080x1920', help='output size for the zoom crop (WxH)')
    p.add_argument('--json', help='write the plan here')
    p.add_argument('--svg', help='write an SVG timeline here')
    p.add_argument('--title', help='title for the SVG timeline')
    p.add_argument('--render', nargs=2, metavar=('INPUT', 'OUTPUT'), help='render with FFmpeg')
    p.add_argument('--audio-only', action='store_true', help='input has no video stream')
    args = p.parse_args(argv)

    words, duration = load(args.transcript, args.duration)
    result = plan(words, duration, args.fps, args.rhythm, args.retakes, args.zoom)

    print(f"{result['duration']:.2f} s -> {result['output_duration']:.2f} s, {len(result['spans'])} spans")
    for r in result['removed']:
        print(f"  - {r['kind']:<8} {r['start']:6.2f}-{r['end']:<6.2f} {r['text']}")
    if result['zoom']['windows']:
        print(f"  zoom ({args.zoom}): " + ', '.join(f'{a:.2f}-{b:.2f}' for a, b in result['zoom']['windows']))
    print(f"  text: {result['text']}")

    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if args.svg:
        svg = timeline.render(words, result['spans'], result['removed'], duration, result['zoom']['windows'],
                              title=args.title or Path(args.transcript).stem)
        Path(args.svg).write_text(svg, encoding='utf-8')
    if args.render:
        if not shutil.which('ffmpeg'):
            sys.exit('ffmpeg not found on PATH')
        zf = []
        if result['zoom']['windows'] and not args.audio_only:
            w, h = (int(x) for x in args.size.lower().split('x'))
            zf, _ = zoom.filters(remap_words(words, result['spans']), result['output_duration'], args.zoom, w, h)
        cmd = ffmpeg.command(args.render[0], args.render[1], result['spans'],
                             video=not args.audio_only, zoom_filters=zf)
        subprocess.run(cmd, check=True)
        print(f'  rendered: {args.render[1]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
