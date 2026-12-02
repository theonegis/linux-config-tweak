import http.client
from pathlib import Path
import subprocess
import sys
import unittest


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(__file__).resolve().parents[1]
        cls.server = subprocess.Popen(
            [sys.executable, str(directory / "server.py"), "--port", "0"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        cls.addClassCleanup(cls.stop_server)
        address = cls.server.stdout.readline().strip()
        if not address.startswith("http://127.0.0.1:"):
            raise AssertionError(f"Server did not listen on loopback: {cls.server.stderr.read()}")
        cls.port = int(address.rsplit(":", 1)[1])

    @classmethod
    def stop_server(cls):
        cls.server.terminate()
        cls.server.communicate(timeout=5)

    def request(self, path, method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.getheader("Content-Security-Policy"), response.read()
        finally:
            connection.close()

    def test_serves_the_app_and_manifest(self):
        status, csp, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("JitWord", body.decode())
        self.assertIn("connect-src 'self' blob: data:", csp)
        self.assertEqual(self.request("/manifest.webmanifest")[0], 200)

    def test_rejects_nonlocal_host(self):
        self.assertEqual(self.request("/", headers={"Host": "other.example"})[0], 400)

    def test_only_serves_application_assets(self):
        for path in ("/", "/app.js", "/styles.css", "/icon-192.png"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path, method="HEAD")[0], 200)
        for path in ("/cdn/", "/../server.py", "/server.py", "/tests/test_server.py"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)


if __name__ == "__main__":
    unittest.main()
