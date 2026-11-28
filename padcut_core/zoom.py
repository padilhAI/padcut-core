"""Automatic punch-in on emphasis, without aggressive motion.

Moments are picked from the edited transcript (output timeline):
- a sentence that starts after a pause;
- a question or exclamation (the only case allowed to open the clip).

Each zoom eases in over RAMP s, holds until the sentence ends (MAX_HOLD s at most)
and eases out over RAMP s, with at least MIN_GAP s between zooms. The result is a
per-frame FFmpeg expression, so the zoom is rendered in the same pass as the edit.
"""
import re

LEVELS = {'soft': .06, 'medium': .12}
RAMP = .35
MIN_GAP = 6.0
MIN_HOLD = 1.0
MAX_HOLD = 3.5
PAUSE = .45
END = re.compile(r'[.!?…]["”’]*$')
EMPHASIS = re.compile(r'[!?]["”’]*$')


def moments(words, duration):
    """Zoom windows ``[(start, end)]``, ordered, non-overlapping and spaced by MIN_GAP."""
    windows, last_end = [], -MIN_GAP
    n = len(words)
    for i, w in enumerate(words):
        pause = w['start'] - words[i - 1]['end'] if i else w['start']
        starts_sentence = i == 0 or bool(END.search(words[i - 1]['word']))
        if not starts_sentence or (i and pause < PAUSE):
            continue
        j = i
        while j < n - 1 and not END.search(words[j]['word']):
            j += 1
        strong = bool(EMPHASIS.search(words[j]['word']))
        if i == 0 and not strong:
            continue  # only open the clip with a zoom if the first sentence is a question or exclamation
        a = max(0.0, w['start'] - .05)
        b = min(words[j]['end'] + .2, a + MAX_HOLD + 2 * RAMP, duration - .2)
        if b - a < MIN_HOLD + 2 * RAMP or a < last_end + MIN_GAP:
            continue
        windows.append((round(a, 3), round(b, 3)))
        last_end = b
    return windows


def expression(windows, amount):
    """Scale factor as a function of t: 1 outside windows, 1+amount on hold, smoothstep ramps."""
    if not windows:
        return '1'
    s = '+'.join(f'clip(min((t-{a})/{RAMP}\\,({b}-t)/{RAMP})\\,0\\,1)' for a, b in windows)
    return f'(1+{amount}*(({s})*({s})*(3-2*({s}))))'


def filters(words, duration, level, out_w, out_h):
    """FFmpeg filters (per-frame scale + crop) and the windows, or ``([], [])`` when there is no zoom."""
    amount = LEVELS.get(level)
    windows = moments(words, duration) if amount else []
    if not windows:
        return [], []
    z = expression(windows, amount)
    # Even size, crop slightly above centre (face height), no black bars.
    return [f"scale=w='trunc(iw*{z}/2)*2':h='trunc(ih*{z}/2)*2':eval=frame:flags=bicubic",
            f'crop={out_w}:{out_h}:(iw-ow)/2:(ih-oh)*0.4'], windows
