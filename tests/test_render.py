"""FFmpeg graph, CLI and SVG timeline."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from padcut_core import ffmpeg
from padcut_core.__main__ import main, plan
from padcut_core.timeline import render
from tests.test_retakes import speech

SPANS = [{'start': 0.5, 'end': 1.5}, {'start': 2.0, 'end': 2.75}]


class Graph(unittest.TestCase):
    def test_trim_concat_and_fades(self):
        graph, v, a = ffmpeg.filter_graph(SPANS)
        self.assertEqual((v, a), ('[vc]', '[ac]'))
        self.assertIn('[0:v]trim=start=0.500:end=1.500', graph)
        self.assertIn('[0:a]atrim=start=2.000:end=2.750', graph)
        self.assertIn('afade=t=out:st=0.990:d=0.01', graph)
        self.assertTrue(graph.endswith('[v0][a0][v1][a1]concat=n=2:v=1:a=1[vc][ac]'))

    def test_audio_only_and_zoom_label(self):
        graph, v, a = ffmpeg.filter_graph(SPANS, video=False)
        self.assertIsNone(v)
        self.assertNotIn('[0:v]', graph)
        _, v, _ = ffmpeg.filter_graph(SPANS, zoom_filters=['scale=iw:ih'])
        self.assertEqual(v, '[vz]')
        with self.assertRaises(ValueError):
            ffmpeg.filter_graph([])


class Cli(unittest.TestCase):
    def test_plan_json_and_svg(self):
        w = speech('Bom dia.', .4, 'O cliente não compra', 1.0,
                   'O cliente não compra o produto, ele compra o resultado.')
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 't.json'
            src.write_text(json.dumps({'duration': w[-1]['end'] + 1, 'words': w}), encoding='utf-8')
            main([str(src), '--retakes', '--json', str(Path(tmp) / 'p.json'), '--svg', str(Path(tmp) / 't.svg')])
            p = json.loads((Path(tmp) / 'p.json').read_text(encoding='utf-8'))
            self.assertEqual(p['text'], 'Bom dia. O cliente não compra o produto, ele compra o resultado.')
            self.assertEqual([r['kind'] for r in p['removed']], ['retake'])
            svg = (Path(tmp) / 't.svg').read_text(encoding='utf-8')
            self.assertTrue(svg.startswith('<svg') and svg.endswith('</svg>'))
            self.assertIn('O cliente não compra', svg)
            self.assertIn(' width="1200" ', svg[:120])
            self.assertIn('viewBox="0 0 1200 ', svg[:160])

    def test_svg_keeps_the_requested_width(self):
        # the per-word ticks must not overwrite the canvas width
        w = speech('Bom dia.', .4, 'Hoje eu quero falar de preço.')
        p = plan(w, w[-1]['end'] + 1)
        svg = render(w, p['spans'], p['removed'], w[-1]['end'] + 1, width=900)
        self.assertTrue(svg.startswith('<svg xmlns="http://www.w3.org/2000/svg" width="900" '))
        self.assertIn('viewBox="0 0 900 ', svg[:160])

    def test_svg_escapes_text(self):
        w = speech('a <b> & c.')
        p = plan(w, w[-1]['end'] + 1)
        self.assertIn('&lt;b&gt;', render(w, p['spans'], p['removed'], w[-1]['end'] + 1))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg not available')
class RealRender(unittest.TestCase):
    def test_output_duration_matches_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / 'in.mp4', Path(tmp) / 'out.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=30:d=4',
                            '-f', 'lavfi', '-i', 'sine=f=440:d=4', '-shortest', '-pix_fmt', 'yuv420p', str(src)],
                           check=True)
            subprocess.run(ffmpeg.command(src, dst, SPANS), check=True)
            probe = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(dst)]
            out = subprocess.run(probe, check=True, capture_output=True, text=True).stdout
            self.assertAlmostEqual(float(out), 1.75, delta=.1)


if __name__ == '__main__':
    unittest.main()
