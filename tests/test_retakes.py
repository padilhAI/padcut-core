"""Retakes, glued repeats and custom pauses.

Sample speech is Brazilian Portuguese, the language the tool was built for."""
import unittest

from padcut_core.spans import build_spans, find_retakes, plan_spans, remap_words, silence_rule


def speech(*parts, speaker=None):
    """Fake ASR output. parts: texts and pauses (float seconds). Each word lasts 0.3 s, 0.05 s apart."""
    words, t = [], 1.0
    for part in parts:
        if isinstance(part, int | float):
            t += part
            continue
        text, who = (part if isinstance(part, tuple) else (part, speaker))
        for w in text.split():
            item = {'id': len(words), 'word': w, 'start': round(t, 3), 'end': round(t + .3, 3)}
            if who is not None:
                item['speaker'] = who
            words.append(item)
            t += .35
    return words


def removed_text(words):
    return [' '.join(words[k]['word'] for k in range(s, e + 1)) for s, e, _ in find_retakes(words, 0, len(words) - 1)]


class Retakes(unittest.TestCase):
    def test_restart_after_hesitation(self):
        w = speech('O cliente não compra', 1.0, 'O cliente não compra o produto, ele compra o resultado.')
        self.assertEqual(removed_text(w), ['O cliente não compra'])

    def test_fragment_without_punctuation(self):
        w = speech('Quando você precifica', .5, 'Quando você precifica pelo custo, perde margem.')
        self.assertEqual(removed_text(w), ['Quando você precifica'])

    def test_partial_restart(self):
        w = speech('O preço certo vem do', .9, 'O preço certo começa no resultado do cliente.')
        self.assertEqual(removed_text(w), ['O preço certo vem do'])

    def test_whole_sentence_repeated(self):
        w = speech('Preço não é custo mais margem.', .4, 'Preço não é custo mais margem.')
        self.assertEqual(removed_text(w), ['Preço não é custo mais margem.'])

    def test_short_interruption_between_attempts(self):
        w = speech('O preço certo', .6, 'Espera.', .6, 'O preço certo começa no resultado.')
        self.assertEqual(removed_text(w), ['O preço certo Espera.'])

    def test_glued_repeat(self):
        w = speech('o cliente o cliente não compra o produto.')
        self.assertEqual(removed_text(w), ['o cliente'])

    def test_drawn_out_sound_transcribed_as_word(self):
        w = speech('para mim,', .2, 'ééé,', .2, 'é algo', .2, 'queee', .2, 'eu quero explicar.')
        found = find_retakes(w, 0, len(w) - 1)
        self.assertEqual([(x[2], ' '.join(w[k]['word'] for k in range(x[0], x[1] + 1))) for x in found],
                         [('stutter', 'ééé,'), ('stutter', 'queee')])

    def test_emphasis_and_repeated_word_are_kept(self):
        for w in (speech('Não, não. Isso não funciona.'),
                  speech('É sobre valor.', .3, 'É sobre valor percebido.'),
                  speech('Vende, vende, vende todo dia.'),
                  speech('A massa ficou boa.'),
                  speech('passo a passo, dia a dia.')):
            self.assertEqual(removed_text(w), [], ' '.join(x['word'] for x in w))

    def test_different_speakers_are_not_a_retake(self):
        w = speech(('vamos falar de preço', 'A'), 1.0, ('vamos falar de preço agora mesmo', 'B'))
        self.assertEqual(removed_text(w), [])

    def test_distant_restart_does_not_count(self):
        w = speech('O cliente não compra', 9.0, 'O cliente não compra o produto.')
        self.assertEqual(removed_text(w), [])


class Plan(unittest.TestCase):
    def test_spans_without_the_retake(self):
        w = speech('Bom dia.', .4, 'O cliente não compra', 1.0,
                   'O cliente não compra o produto, ele compra o resultado.')
        spans, removed = plan_spans([(0, len(w) - 1)], w, 30, 60, 'natural', retake=True)
        self.assertEqual([r['text'] for r in removed], ['O cliente não compra'])
        self.assertEqual(removed[0]['kind'], 'retake')
        text = ' '.join(x['word'] for x in remap_words(w, spans))
        self.assertEqual(text, 'Bom dia. O cliente não compra o produto, ele compra o resultado.')
        plain, nothing = plan_spans([(0, len(w) - 1)], w, 30, 60, 'natural', retake=False)
        self.assertEqual(nothing, [])
        self.assertLess(sum(s['end'] - s['start'] for s in spans), sum(s['end'] - s['start'] for s in plain))

    def test_no_safe_gap_keeps_speech(self):
        w = speech('o cliente o cliente não compra.')
        for i in range(1, len(w)):  # words glued together: no safe edge
            w[i]['start'] = w[i - 1]['end']
        spans, removed = plan_spans([(0, len(w) - 1)], w, 30, 60, 'natural', retake=True)
        self.assertEqual(removed, [])
        self.assertEqual(' '.join(x['word'] for x in remap_words(w, spans)), 'o cliente o cliente não compra.')

    def test_several_ranges_from_the_editor(self):
        w = speech('Primeira frase aqui.', .4, 'Segunda frase fica fora.', .4, 'o cliente o cliente volta.')
        spans, removed = plan_spans([(0, 2), (7, len(w) - 1)], w, 30, 60, 'natural', retake=True)
        self.assertEqual(' '.join(x['word'] for x in remap_words(w, spans)), 'Primeira frase aqui. o cliente volta.')


class CustomPauses(unittest.TestCase):
    def test_rule_is_clamped(self):
        self.assertEqual(silence_rule('natural'), {'min_gap': .8, 'keep_sentence': True, 'pad': .10})
        r = silence_rule('custom', {'min_gap': 0.01, 'pad': 5, 'keep_sentence': False})
        self.assertEqual(r, {'min_gap': .2, 'pad': .30, 'keep_sentence': False})
        self.assertEqual(silence_rule('custom', {'min_gap': 'x'})['min_gap'], .8)

    def test_short_pause_cut_only_in_custom(self):
        w = speech('uma pausa', .45, 'no meio da frase')
        natural = build_spans({'first_word': 0, 'last_word': len(w) - 1}, w, 30, 60, 'natural')
        curto = build_spans({'first_word': 0, 'last_word': len(w) - 1}, w, 30, 60, 'custom',
                            {'min_gap': .3, 'pad': .05, 'keep_sentence': False})
        self.assertEqual(len(natural), 1)
        self.assertEqual(len(curto), 2)


if __name__ == '__main__':
    unittest.main()
