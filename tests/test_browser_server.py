"""The page in a browser: what is answered, and to whom."""
import http.client
import json
import socket
import threading
import unittest
from unittest.mock import patch

from server_inputs import app


class BrowserServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = app.Server(('127.0.0.1', 0), app.Handler)
        cls.addClassCleanup(cls.server.server_close)
        quiet = patch.object(app.Handler, 'log_message', lambda *args: None)
        quiet.start()
        cls.addClassCleanup(quiet.stop)
        thread = threading.Thread(target=cls.server.serve_forever)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def ask(self, path, body=None, host='127.0.0.1:8765', **headers):
        """(status, headers, body) of one request with exactly these headers."""
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=30)
        self.addCleanup(connection.close)
        connection.putrequest('GET' if body is None else 'POST', path, skip_host=True, skip_accept_encoding=True)
        headers = {name.replace('_', '-'): value for name, value in headers.items()}
        if host is not None:
            headers['Host'] = host
        data = b'' if body is None else json.dumps(body).encode()
        if data:
            headers['Content-Length'] = str(len(data))
        for name, value in headers.items():
            connection.putheader(name, value)
        try:
            connection.endheaders(data or None)
            answer = connection.getresponse()
            return answer.status, answer.headers, answer.read()
        except ConnectionError:
            # A refused request is not read to its end, so closing it can overtake the answer.
            self.assertTrue(data, 'a request without a body must be answered')
            return 403, {}, b''

    def test_a_page_that_asks_for_everything_at_once_is_not_refused(self):
        # The server is busy and takes no connection yet.
        with app.Server(('127.0.0.1', 0), app.Handler) as server:
            for _ in range(2*len(app.Handler.assets)):
                connection = socket.create_connection(server.server_address, timeout=30)
                self.addCleanup(connection.close)

    def test_every_part_of_the_page_carries_the_rules(self):
        for path in ['/']+['/'+name for name in sorted(app.Handler.assets)]+['/api/defaults']:
            with self.subTest(path=path):
                status, headers, body = self.ask(path)
                self.assertEqual((status, bool(body)), (200, True))
                rules = headers['Content-Security-Policy']
                self.assertIn("script-src 'self';", rules)
                self.assertIn("frame-ancestors 'none'", rules)
                self.assertEqual([headers[name] for name in ('X-Frame-Options', 'Referrer-Policy', 'X-Content-Type-Options')],
                                 ['DENY', 'no-referrer', 'nosniff'])
        # The rules allow no script inside the page itself.
        page = (app.WEB/'index.html').read_text(encoding='utf8')
        self.assertNotRegex(page, r'<script(?![^>]*\bsrc=)|\son[a-z]+=')

    def test_only_this_computer_by_its_own_name_is_answered(self):
        for host in ('localhost:8765', '127.0.0.1:8765', '[::1]:8765', 'LOCALHOST', '127.0.0.1'):
            self.assertEqual(self.ask('/', host=host)[0], 200, host)
        for host in ('evil.example', '127.0.0.1.evil.example', 'localhost.evil.example:8765', '127.0.0.1@evil.example', '127.0.0.1:8765/x',
                     '192.168.0.5:8765', 'localhost.', '', None):
            self.assertEqual(self.ask('/', host=host)[0], 403, host)
            self.assertEqual(self.ask('/api/defaults', host=host)[0], 403, host)
            self.assertEqual(self.ask('/api/desktop-presence', {}, host=host)[0], 403, host)

    def test_only_pages_of_this_server_may_call_it(self):
        for site, allowed in (('same-origin', True), ('none', True), ('same-site', False), ('cross-site', False)):
            for body in (None, {'path': ''}):
                status = self.ask('/api/status' if body is None else '/api/unknown', body, Sec_Fetch_Site=site)[0]
                self.assertEqual(status != 403, allowed, (site, body))
        self.assertEqual(self.ask('/api/unknown', {'a': 1}, Origin='http://localhost:3000')[0], 403)
        self.assertNotEqual(self.ask('/api/unknown', {'a': 1}, Origin='http://127.0.0.1:8765')[0], 403)

    def test_files_that_are_not_part_of_the_page_are_not_served(self):
        for path in ('/manifest.json', '/catalog.json', '/../fm27_tactics_server.py'):
            self.assertGreaterEqual(self.ask(path)[0], 400, path)
        # Browsers ask for an icon by themselves. There is none, which is not an error.
        status, _, body = self.ask('/favicon.ico')
        self.assertEqual((status, body), (204, b''))

    def test_a_season_with_whole_tactics_is_not_too_large(self):
        self.assertEqual(app.request_size_limit('/api/season/run'), app.request_size_limit('/api/run-tactical-screen'))


if __name__ == '__main__':
    unittest.main()
