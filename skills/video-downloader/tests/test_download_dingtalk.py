"""Offline integration checks: real TS segments, HTTP, ffmpeg, and ffprobe."""
import base64
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

spec = importlib.util.spec_from_file_location(
    "dingtalk", Path(__file__).parents[1] / "scripts/download_dingtalk.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def serving(directory):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(directory)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/playlist.m3u8"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Requires ffmpeg/ffprobe')
class DownloadIntegration(unittest.TestCase):
    def test_complete_download_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run([
                'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x90:rate=10',
                '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100', '-t', '5',
                '-c:v', 'libx264', '-g', '10', '-c:a', 'aac', '-f', 'hls',
                '-hls_time', '1', '-hls_list_size', '0', str(root / 'playlist.m3u8')
            ], check=True)
            text = (root / 'playlist.m3u8').read_text()
            # Include signed-looking query strings without retaining any real credentials.
            text = '\n'.join(line + '?auth_key=fixture' if line.endswith('.ts') else line
                             for line in text.splitlines())
            response = root / 'response.json'
            response.write_text(json.dumps({'base64Encoded': True,
                                           'body': base64.b64encode(text.encode()).decode()}))
            output = root / 'output.mp4'
            with serving(root) as base:
                info = module.download(response, base, output)
                self.assertEqual({s['codec_type'] for s in info['streams']}, {'video', 'audio'})
                self.assertAlmostEqual(float(info['format']['duration']), 5, delta=0.3)
                original = output.read_bytes()
                with self.assertRaises(FileExistsError):
                    module.download(response, base, output)
                self.assertEqual(output.read_bytes(), original)
            self.assertFalse(list(root.glob('.dingtalk-download-*')))

    def test_invalid_download_does_not_publish_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'error.ts').write_text('<html>Access denied</html>')
            manifest = root / 'playlist.m3u8'
            manifest.write_text('#EXTM3U\n#EXTINF:1,\nerror.ts\n#EXT-X-ENDLIST\n')
            output = root / 'output.mp4'
            with serving(root) as base, self.assertRaises(RuntimeError):
                module.download(manifest, base, output)
            self.assertFalse(output.exists())
            self.assertFalse(list(root.glob('.dingtalk-download-*')))

    def test_reject_live_and_unsupported_formats(self):
        for text in (
            '#EXTM3U\n#EXTINF:1,\npart.ts\n',
            '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:1,\npart.ts\n#EXT-X-ENDLIST',
            '#EXTM3U\n#EXT-X-DISCONTINUITY\n#EXTINF:1,\npart.ts\n#EXT-X-ENDLIST',
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                module.parse_manifest(text, 'https://example.com/playlist.m3u8')


if __name__ == '__main__':
    unittest.main()
