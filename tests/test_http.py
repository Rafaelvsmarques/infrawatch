import http.client
import json
import threading
import unittest

from infrawatch.core import Monitor
from infrawatch.server import DashboardServer


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.monitor = Monitor(":memory:")
        cls.monitor.tick()
        cls.server = DashboardServer(("127.0.0.1", 0), cls.monitor)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.monitor.close()

    def request(self, path="/", method="GET", headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, response.headers, response.read().decode()
        finally:
            conn.close()

    def test_dashboard_served(self):
        status, headers, body = self.request()
        self.assertEqual(200, status)
        self.assertIn("Run checks now", body)
        self.assertEqual("DENY", headers["X-Frame-Options"])

    def test_state_and_tick(self):
        status, _, body = self.request("/api/state")
        self.assertEqual(200, status)
        before = json.loads(body)["runs"]
        status, _, body = self.request("/api/tick", "POST", {"X-InfraWatch-Action": "run-checks"})
        self.assertEqual(200, status)
        self.assertEqual(before + 1, json.loads(body)["run_id"])

    def test_csv_and_metrics(self):
        status, headers, body = self.request("/api/incidents.csv")
        self.assertEqual(200, status)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn("peak_status", body)
        status, _, body = self.request("/metrics")
        self.assertEqual(200, status)
        self.assertIn("infrawatch_open_incidents", body)

    def test_foreign_origin_blocked(self):
        status, _, _ = self.request("/api/tick", "POST", {"X-InfraWatch-Action":"run-checks", "Origin":"http://example.test"})
        self.assertEqual(403, status)

    def test_action_header_required(self):
        status, _, _ = self.request("/api/tick", "POST")
        self.assertEqual(403, status)

    def test_untrusted_host_and_unknown_path(self):
        self.assertEqual(403, self.request("/", headers={"Host":"example.test"})[0])
        self.assertEqual(404, self.request("/missing")[0])

    def test_post_body_rejected(self):
        self.assertEqual(400, self.request("/api/tick", "POST", {"X-InfraWatch-Action":"run-checks"}, "unexpected")[0])


if __name__ == "__main__":
    unittest.main()
