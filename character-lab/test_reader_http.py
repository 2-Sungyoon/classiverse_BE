"""Loopback coverage for the reader API, without a personal bookshelf or a live model."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from uuid import uuid4

import server
from production.evaluate import bookmark, cursor


class ReaderHttpTests(unittest.TestCase):
    def test_route_on_complete_stale_and_cross_origin_requests(self):
        with TemporaryDirectory() as folder, ThreadingHTTPServer((server.HOST, 0), server.Handler) as http:
            port = http.server_port
            with patch.multiple(server, PORT=port, STORY_DB=Path(folder)/'story.db',
                                QUALITY_DB=Path(folder)/'quality.db'), patch.object(server.Handler, 'log_message'):
                thread = Thread(target=http.serve_forever, kwargs={'poll_interval': 0.05})
                thread.start()
                try:
                    self.exercise(port)
                finally:
                    http.shutdown()
                    thread.join()

    def exercise(self, port):
        origin = f'http://{server.HOST}:{port}'

        def post(op, action, expected=200, origin_header=origin, **fields):
            request = dict(op=op, action=action, work='pride-and-prejudice', chapter='ball',
                           actor='liz', requestId=uuid4().hex, **fields)
            conn = HTTPConnection(server.HOST, port, timeout=5)
            try:
                conn.request('POST', '/api', json.dumps(request),
                             {'Content-Type': 'application/json', 'Origin': origin_header})
                response = conn.getresponse()
                self.assertEqual(response.status, expected)
                self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
                self.assertEqual(response.getheader('Referrer-Policy'), 'no-referrer')
                return json.loads(response.read())
            finally:
                conn.close()

        intro = post('persona', 'history')
        # The total upload limit is checked against the header before reading the body.
        conn = HTTPConnection(server.HOST, port, timeout=5)
        try:
            conn.request('POST', '/api', headers={'Content-Type': 'application/json',
                         'Origin': origin, 'Content-Length': str(8 * 1024 * 1024 + 1)})
            self.assertEqual(conn.getresponse().status, 413)
        finally:
            conn.close()
        error = post('persona', 'ask', expected=413, q='시연용' * 65536)
        self.assertNotIn('시연용', error['error'])
        self.assertEqual(post('persona', 'history'), intro)
        post('persona', 'route', expected=400, **bookmark(intro))
        state = post('story', 'read')
        lines = [state['text']]
        while state['choices']:
            state = post('story', 'next', choice=0, **cursor(state))
            lines.append(state['text'])
        done = post('story', 'finish', **cursor(state))
        post('persona', 'route', expected=409, **bookmark(intro))
        current = post('persona', 'history')
        post('persona', 'route', expected=403, origin_header='https://example.invalid', **bookmark(current))
        saved = post('persona', 'route', **bookmark(current))
        self.assertEqual(saved, dict(lines=lines, choices=done['picked'], revision=done['revision']))
        self.assertEqual(post('persona', 'history'), current)
