"""padcut_core: word-accurate edit planning for talking-head video.

Extracted from Pad Cut AI, a desktop app that turns long videos into vertical clips.
"""
from .spans import RHYTHMS, build_spans, find_retakes, plan_spans, remap_words, silence_rule
from .words import normalize_words, phrases

__all__ = ['RHYTHMS', 'build_spans', 'find_retakes', 'normalize_words', 'phrases', 'plan_spans',
           'remap_words', 'silence_rule']
__version__ = '0.1.0'
