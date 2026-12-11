import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from schedule_download import handle


class Response:
    def __init__(self, headers=None):
        self.headers = headers or {}
        self.wfile = io.BytesIO()
        self.output = {}
    def send_response(self, status): self.status = status
    def send_header(self, key, value): self.output[key] = value
    def end_headers(self): pass
    def send_error(self, status, message): self.status = status


class ScheduleDownloadTests(unittest.TestCase):
    def test_resume_and_changed_entity_never_mix_versions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); (root/'data').mkdir()
            target = root/'data/mybus-combined.gz'; target.write_bytes(b'abcdefghij')
            app = SimpleNamespace(root=root)
            url = '/combined/SchedulesService.svc/GetScheduleFile'
            first = Response(); self.assertTrue(handle(app, first, url))
            tag = first.output['ETag']
            resumed = Response({'Range':'bytes=4-', 'If-Range':tag}); handle(app, resumed, url)
            self.assertEqual(resumed.status, 206)
            self.assertEqual(resumed.output['Content-Range'], 'bytes 4-9/10')
            self.assertEqual(resumed.wfile.getvalue(), b'efghij')
            changed = Response({'Range':'bytes=4-', 'If-Range':'"previous"'}); handle(app, changed, url)
            self.assertEqual(changed.status, 200); self.assertEqual(changed.wfile.getvalue(), b'abcdefghij')
            for value in ('bytes=10-', 'bytes=-5', 'bytes=8-2', 'bytes=0-1,4-5'):
                bad = Response({'Range':value}); handle(app, bad, url)
                self.assertEqual(bad.status, 416); self.assertEqual(bad.output['Content-Range'], 'bytes */10')

    def test_active_file_served_without_constructing_passenger_network(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); stage=root/'generation'; (stage/'data').mkdir(parents=True)
            (stage/'data/mybus-combined.gz').write_bytes(b'data')
            (root/'wszystko-active.json').write_text(json.dumps({'directory':'generation'}))
            app=SimpleNamespace(root=root,regional_source_root=root)
            response=Response({'Range':'bytes=0-0'})
            handle(app,response,'/wszystko/SchedulesService.svc/GetScheduleFile')
            self.assertEqual(response.status,206); self.assertEqual(response.wfile.getvalue(),b'd')
            self.assertFalse(handle(app,Response(),'/wszystko/SchedulesService.svc/GetVehicles'))
