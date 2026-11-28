"""Emphasis zoom: moment picking, easing curve and a real FFmpeg frame."""
import shutil
import subprocess
import unittest

from padcut_core import zoom
from tests.test_retakes import speech


def value(expr, t):
    """Evaluate the FFmpeg expression in Python (clip/min and the escaped comma)."""
    py = expr.replace('\\,', ',')
    return eval(py, {'clip': lambda x, a, b: max(a, min(b, x)), 'min': min, 't': t})  # noqa: S307 - expression built by the test


class Moments(unittest.TestCase):
    def test_sentence_after_pause_and_opening_question(self):
        w = speech('Você já calculou o preço pelo resultado?', 1.0, 'Quase ninguém faz isso no começo.', .2,
                 'E sai caro.', 2.0, 'A virada acontece quando você muda a pergunta que faz ao cliente.')
        windows = zoom.moments(w, w[-1]['end'] + 1)
        self.assertEqual(len(windows), 2)
        self.assertAlmostEqual(windows[0][0], w[0]['start'] - .05, places=2)  # opens on the question
        second = next(x for x in w if x['word'] == 'A')
        self.assertAlmostEqual(windows[1][0], second['start'] - .05, places=2)  # sentence after a long pause

    def test_no_pause_no_zoom_and_min_gap(self):
        w = speech('Uma frase normal.', .1, 'Outra frase sem pausa.', .1, 'Mais uma frase comum aqui.')
        self.assertEqual(zoom.moments(w, 20), [])
        w = speech('Começo normal.', .6, 'Primeira ênfase depois da pausa aqui.', .6, 'Segunda logo depois da outra.')
        self.assertEqual(len(zoom.moments(w, 30)), 1)  # the second one would land before MIN_GAP

    def test_too_short_and_clip_end(self):
        w = speech('Começo normal.', .6, 'Curta.')
        self.assertEqual(zoom.moments(w, 20), [])
        w = speech('Começo normal da conversa.', .6, 'Frase longa o bastante para o zoom entrar.')
        (a, b), = zoom.moments(w, w[-1]['end'] + .1)
        self.assertLessEqual(b, w[-1]['end'] + .1 - .2 + 1e-9)
        self.assertLessEqual(b - a, zoom.MAX_HOLD + 2 * zoom.RAMP + 1e-9)


class Curve(unittest.TestCase):
    def test_values(self):
        e = zoom.expression([(2.0, 5.0)], .12)
        self.assertAlmostEqual(value(e, 1.0), 1.0)
        self.assertAlmostEqual(value(e, 3.5), 1.12)                          # holding at peak
        self.assertAlmostEqual(value(e, 2 + zoom.RAMP / 2), 1.06, places=6)  # middle of the ramp
        self.assertAlmostEqual(value(e, 6.0), 1.0)
        self.assertEqual(zoom.expression([], .12), '1')

    def test_off_and_levels(self):
        w = speech('Você topa?', 1.0, 'Então vamos lá com calma agora.')
        self.assertEqual(zoom.filters(w, 10, 'off', 1080, 1920), ([], []))
        f, windows = zoom.filters(w, 10, 'soft', 1080, 1920)
        self.assertTrue(windows)
        self.assertIn('eval=frame', f[0])
        self.assertEqual(f[1], 'crop=1080:1920:(iw-ow)/2:(ih-oh)*0.4')


@unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg not available')
class RealFFmpeg(unittest.TestCase):
    def test_frame_keeps_size_and_has_no_borders(self):
        w = speech('Você topa?', 1.0, 'Então vamos lá com calma agora mesmo.')
        filters, windows = zoom.filters(w, 6, 'medium', 108, 192)
        mid = (windows[0][0] + windows[0][1]) / 2
        graph = '[0:v]' + ','.join(filters) + '[v]'
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=0x3a2d24:s=108x192:d=6:r=30',
                              '-filter_complex', graph, '-map', '[v]', '-ss', f'{mid:.2f}', '-frames:v', '1',
                              '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], check=True, capture_output=True).stdout
        self.assertEqual(len(raw), 108 * 192 * 3)         # same output size while zoomed in
        corner, centre = raw[0:3], raw[(96 * 108 + 54) * 3:(96 * 108 + 54) * 3 + 3]
        self.assertEqual(corner, centre)                  # no black bar at the edge


if __name__ == '__main__':
    unittest.main()
