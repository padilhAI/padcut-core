"""Turn a word range into the exact pieces of media to keep.

Two independent passes, both working only on gaps *between* words:

1. **Retakes** (``find_retakes``): the speaker starts a sentence, stops and says
   it again. The earlier attempt is dropped and the last version is kept. Also
   catches glued repeats ("the client the client buys") and drawn-out sounds
   the ASR writes as a word ("ééé", "sooo").
2. **Pauses** (``build_spans``): silences longer than a threshold are removed,
   leaving a small breathing margin, with every edge snapped to video frames.

The whole module is deliberately conservative: when there is no safe gap to cut
on, the speech is kept intact. A missed retake is a small loss; a word cut in
half ruins the clip.
"""
import math
import re
import unicodedata
from difflib import SequenceMatcher

from .words import SENTENCE_END

# Rhythm presets: pauses longer than ``min_gap`` inside the clip are removed.
# "natural" keeps the pause after a full sentence; "dynamic" shortens every pause.
RHYTHMS = {
    'original': None,
    'natural': {'min_gap': .8, 'keep_sentence': True, 'pad': .10},
    'dynamic': {'min_gap': .45, 'keep_sentence': False, 'pad': .09},
}
# "custom" rhythm: the user picks the shortest pause that gets cut and the margin left around speech.
SILENCE_LIMITS = {'min_gap': (.2, 3.0), 'pad': (.03, .30)}


def silence_rule(rhythm, silence=None):
    """Pause-cutting rule: a preset, or one built (and clamped) from custom options."""
    if rhythm != 'custom':
        return RHYTHMS.get(rhythm)
    silence = silence or {}

    def clamp(key, default):
        lo, hi = SILENCE_LIMITS[key]
        try:
            return min(hi, max(lo, float(silence.get(key, default))))
        except (TypeError, ValueError):
            return default
    return {'min_gap': clamp('min_gap', .8), 'pad': clamp('pad', .10),
            'keep_sentence': bool(silence.get('keep_sentence', True))}


def build_spans(c, words, fps, duration, rhythm='natural', silence=None):
    """Cut only on confirmed gaps between words, rounding to frames without eating into speech."""
    a, b = c['first_word'], c['last_word']
    start = max(0, words[a]['start'] - .08)
    end = min(duration, words[b]['end'] + .15)
    sf, ef = math.floor(start * fps + 1e-8), math.ceil(end * fps - 1e-8)
    if a and sf / fps < words[a - 1]['end']:
        sf = math.ceil(words[a - 1]['end'] * fps - 1e-8)
    if b + 1 < len(words) and ef / fps > words[b + 1]['start']:
        ef = math.floor(words[b + 1]['start'] * fps + 1e-8)
    ef = min(ef, math.floor(duration * fps + 1e-6))
    if sf / fps > words[a]['start'] + 1e-6 or ef / fps < words[b]['end'] - 1e-6 or ef <= sf:
        raise ValueError('No safe gap between words at the clip edge. Review this range.')
    frame_spans, cursor = [], sf
    rule = silence_rule(rhythm, silence)
    if rule:
        for i in range(a, b):
            left, right = words[i], words[i + 1]
            if right['start'] - left['end'] < rule['min_gap']:
                continue
            if rule['keep_sentence'] and re.search(r'[.!?…]$', left['word']):
                continue
            cut_start = math.ceil((left['end'] + rule['pad']) * fps - 1e-8)
            cut_end = math.floor((right['start'] - rule['pad']) * fps + 1e-8)
            # An overlapping word (two people talking) makes the gap unsafe.
            if any(w['start'] < cut_end / fps and w['end'] > cut_start / fps for w in words[a:b + 1]):
                continue
            if cut_end > cut_start and cut_start > cursor and cut_end < ef:
                frame_spans.append((cursor, cut_start))
                cursor = cut_end
    frame_spans.append((cursor, ef))
    return [{'start': s / fps, 'end': e / fps} for s, e in frame_spans]


# ---------- retakes and repeats ----------
RETAKE_MAX_GAP = 8.0      # the restart must come soon after (seconds)
RETAKE_SEGMENT_GAP = .45  # pause that separates speech segments
RETAKE_EDGE_GAP = .08     # minimum margin to drop a single word without touching its neighbour
_PUNCT = re.compile(r'[^\w]+', re.UNICODE)


def _token(word):
    return _PUNCT.sub('', unicodedata.normalize('NFC', str(word)).lower())


def _segments(words, a, b):
    segs, start = [], a
    for i in range(a, b + 1):
        gap = words[i + 1]['start'] - words[i]['end'] if i < b else 0
        if SENTENCE_END.search(words[i]['word']) or gap >= RETAKE_SEGMENT_GAP or i == b:
            segs.append((start, i))
            start = i + 1
    return segs


def _same_speaker(words, i, j):
    return words[i].get('speaker') == words[j].get('speaker')


def _drawn_out_sound(word):
    """A token with the same letter three or more times in a row ("ééé", "sooo", "ahhh").

    This is different from emphatic repetition ("no, no"), which is kept.
    """
    return bool(re.search(r'(.)\1\1', _token(word), re.IGNORECASE))


def _safe_single_word_cut(words, k, a, b):
    """A single word is only removed when there is a real gap on both sides."""
    before = k == a or words[k]['start'] - words[k - 1]['end'] >= RETAKE_EDGE_GAP
    after = k == b or words[k + 1]['start'] - words[k]['end'] >= RETAKE_EDGE_GAP
    return before and after


def find_retakes(words, a, b):
    """Word ranges ``[(first, last, kind)]`` to drop inside ``[a, b]``: the earlier attempt of each retake."""
    segs = _segments(words, a, b)
    toks = [[t for t in (_token(words[k]['word']) for k in range(s, e + 1)) if t] for s, e in segs]
    removed, skip = [], set()
    for i, (s_i, e_i) in enumerate(segs):
        t_i = toks[i]
        if i in skip or len(t_i) < 2:
            continue
        for j in (i + 1, i + 2):
            if j >= len(segs):
                break
            s_j = segs[j][0]
            if words[s_j]['start'] - words[e_i]['end'] > RETAKE_MAX_GAP or not _same_speaker(words, s_i, s_j):
                break
            # Skip over one segment only if it is short (e.g. "Wait." between two attempts).
            if j == i + 2 and len(toks[i + 1]) > 3:
                break
            t_j = toks[j]
            prefix = 0
            while prefix < min(len(t_i), len(t_j)) and t_i[prefix] == t_j[prefix]:
                prefix += 1
            hesitated = words[s_j]['start'] - words[e_i]['end'] >= .8
            complete = bool(SENTENCE_END.search(words[e_i]['word']))
            repeated = len(t_i) >= 4 and SequenceMatcher(None, t_i, t_j[:len(t_i) + 2]).ratio() >= .85
            restarted = prefix == len(t_i) and (not complete or hesitated)
            partial = prefix >= 3 and prefix >= .6 * len(t_i) and prefix < len(t_i) and (not complete or hesitated)
            if repeated or restarted or partial:
                removed.append((s_i, segs[j - 1][1], 'retake'))
                skip.update(range(i, j))
                break
    # Glued repeat inside one segment: "the client the client buys" (2 to 4 words).
    gone = {k for s, e, _ in removed for k in range(s, e + 1)}
    for s, e in segs:
        k = s
        while k <= e:
            hit = False
            for n in (4, 3, 2):
                if k + 2 * n - 1 > e:
                    continue
                first = [_token(words[x]['word']) for x in range(k, k + n)]
                second = [_token(words[x]['word']) for x in range(k + n, k + 2 * n)]
                if all(first) and first == second and not gone & set(range(k, k + 2 * n)) \
                        and words[k + n]['start'] - words[k + n - 1]['end'] < 1.2 and _same_speaker(words, k, k + n):
                    removed.append((k, k + n - 1, 'repeat'))
                    k += n
                    hit = True
                    break
            if not hit:
                k += 1
    # Drawn-out sounds transcribed as a word. Still only cut on a word boundary;
    # if the boundary is not safe, plan_spans keeps the whole speech.
    gone = {k for s, e, _ in removed for k in range(s, e + 1)}
    for k in range(a, b + 1):
        if k not in gone and _drawn_out_sound(words[k]['word']) and _safe_single_word_cut(words, k, a, b):
            removed.append((k, k, 'stutter'))
    return sorted(removed)


def plan_spans(ranges, words, fps, duration, rhythm='natural', retake=False, silence=None):
    """Media spans for a clip built from word ranges ``[(a, b)]``, minus pauses and (optionally) retakes.

    Returns ``(spans, removed)``. If any retake has no safe gap to cut on, all
    retake removals are dropped and the speech is kept whole (never cut a word in half).
    """
    removed_all, kept = [], []
    for a, b in ranges:
        cuts = find_retakes(words, a, b) if retake else []
        cursor = a
        for s, e, kind in cuts:
            if s > cursor:
                kept.append((cursor, s - 1))
            removed_all.append((s, e, kind))
            cursor = e + 1
        if cursor <= b:
            kept.append((cursor, b))
    spans = []
    try:
        for a, b in kept:
            spans += build_spans({'first_word': a, 'last_word': b}, words, fps, duration, rhythm, silence)
    except ValueError:
        if not removed_all:
            raise
        spans, removed_all = [], []  # no safe edge for some retake: keep the speech whole
        for a, b in ranges:
            spans += build_spans({'first_word': a, 'last_word': b}, words, fps, duration, rhythm, silence)
    removed = [{'start': round(words[s]['start'], 2), 'end': round(words[e]['end'], 2), 'kind': kind,
                'text': ' '.join(words[k]['word'] for k in range(s, e + 1))} for s, e, kind in removed_all]
    return spans, removed


def remap_words(words, spans):
    """Words that survive the edit, re-timed to the output timeline (for captions and zoom)."""
    mapped, offset = [], 0.0
    for n, span in enumerate(spans):
        for w in words:
            if w['start'] >= span['start'] - 1e-6 and w['end'] <= span['end'] + 1e-6:
                # seg: source span index, so a caption line never crosses a jump cut.
                mapped.append({**w, 'start': w['start'] - span['start'] + offset,
                               'end': w['end'] - span['start'] + offset, 'seg': n,
                               'src_start': w['start'], 'src_end': w['end']})
        offset += span['end'] - span['start']
    return mapped
