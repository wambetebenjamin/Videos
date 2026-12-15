import hashlib
import http.server
import importlib.util
import contextlib
import io
from unittest.mock import patch
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / 'analyze.py'


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)


class AnalysisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.video = self.root / 'example.mp4'
        writer = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*'mp4v'), 24, (320, 180))
        if not writer.isOpened():
            self.skipTest('OpenCV cannot write mp4v in this environment')
        for frame in range(144):
            colour = (220, 60, 30) if frame < 72 else (10, 200, 230)
            writer.write(np.full((180, 320, 3), colour, dtype=np.uint8))
        writer.release()

    def tearDown(self):
        self.tmp.cleanup()

    def test_report_and_cut(self):
        out = self.root / 'out'
        result = run(self.video, '--output', out, '--frames', 4)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((out / 'report.json').read_text())
        self.assertEqual((report['width'], report['height']), (320, 180))
        self.assertEqual(report['sha256'], hashlib.sha256(self.video.read_bytes()).hexdigest())
        self.assertEqual(len(report['frames']), 4)
        self.assertGreaterEqual(len(report['scenes']), 2)
        self.assertIn('00:00:03.000', [s['start'] for s in report['scenes']])
        self.assertIn('Not generated', (out / 'report.md').read_text())
        self.assertEqual(run(self.video, '--output', out).returncode, 2)

    def test_preserves_nonempty_output(self):
        out = self.root / 'existing'
        out.mkdir()
        sentinel = out / 'keep.txt'
        sentinel.write_text('untouched')
        self.assertEqual(run(self.video, '--output', out).returncode, 2)
        self.assertEqual(sentinel.read_text(), 'untouched')

    def test_public_direct_url(self):
        handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(self.root))
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = run(f'http://127.0.0.1:{server.server_port}/example.mp4', '--output', self.root / 'web', '--frames', 0)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads((self.root / 'web' / 'report.json').read_text())['frames'], [])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_gpu_failure_leaves_basic_report(self):
        out = self.root / 'without-gpu'
        spec = importlib.util.spec_from_file_location('video_edit_analyze', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        errors = io.StringIO()
        with patch.object(module, 'visual_model', side_effect=RuntimeError('no GPU')):
            with contextlib.redirect_stderr(errors):
                result = module.main([str(self.video), '--output', str(out), '--frames', '0', '--ai'])
        self.assertEqual(result, 2)
        self.assertTrue((out / 'report.md').is_file())
        self.assertIn('AI analysis failed', errors.getvalue())

    def test_non_video_and_youtube_are_rejected(self):
        bad = self.root / 'notvideo.txt'
        bad.write_text('not a video')
        self.assertEqual(run(bad, '--output', self.root / 'bad').returncode, 1)
        result = run('https://www.youtube.com/watch?v=example', '--output', self.root / 'youtube')
        self.assertEqual(result.returncode, 1)
        self.assertIn('YouTube', result.stderr)


if __name__ == '__main__':
    unittest.main()
