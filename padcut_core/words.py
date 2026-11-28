"""Word-level transcript handling.

Every edit decision in this package is made on word boundaries coming from an
ASR model (Whisper / faster-whisper style output: ``{"word", "start", "end"}``,
optionally ``"speaker"``). Validating those timestamps up front is what makes
it safe to cut later: if the timing is broken, we refuse instead of guessing.
"""
import math
import re

SENTENCE_END = re.compile(r'[.!?…]["”’]*$')


def normalize_words(raw, duration):
    """Validate and normalise ASR words. Raises ``ValueError`` on unusable timing."""
    if not raw:
        raise ValueError('The transcriber returned no word timestamps.')
    words, previous = [], -1.0
    for w in raw:
        s, e = float(w['start']), float(w['end'])
        text = str(w.get('word', w.get('text', ''))).strip()
        if not text:
            continue
        if not all(math.isfinite(x) for x in [s, e]) or s < 0 or e <= s or e > duration + .25 or s < previous - .05:
            raise ValueError('Word timestamps are invalid or out of order. The transcript needs review.')
        item = {'id': len(words), 'start': s, 'end': min(e, duration), 'word': text}
        if w.get('speaker') is not None:
            item['speaker'] = w['speaker']
        words.append(item)
        previous = s
    if not words:
        raise ValueError('No words found in the audio.')
    return words


def phrases(words):
    """Group words into phrases: sentence punctuation, a pause > 0.7 s or 42 words closes a phrase."""
    result, group = [], []
    for i, w in enumerate(words):
        group.append(w)
        gap = words[i + 1]['start'] - w['end'] if i + 1 < len(words) else 0
        if SENTENCE_END.search(w['word']) or gap > .7 or len(group) >= 42 or i == len(words) - 1:
            result.append({'id': len(result), 'first': group[0]['id'], 'last': group[-1]['id'],
                           'start': group[0]['start'], 'end': group[-1]['end'],
                           'text': ' '.join(x['word'] for x in group)})
            group = []
    return result
