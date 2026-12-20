import csv
import io
import socket
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
import tempfile
import unittest
from pathlib import Path

from infrawatch.core import DEMO_SERVICES, Monitor, Service, local_tcp_probe


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.monitor = Monitor(":memory:")

    def tearDown(self):
        self.monitor.close()

    def test_initial_state(self):
        self.assertEqual(0, self.monitor.state()["runs"])
        self.assertEqual([], self.monitor.state()["services"])

    def test_demo_first_cycle_is_healthy(self):
        self.monitor.tick()
        state = self.monitor.state()
        self.assertEqual(1, state["runs"])
        self.assertTrue(all(s["status"] == "healthy" for s in state["services"]))
        self.assertEqual(3, len(state["logs"]))

    def test_incident_lifecycle_and_no_duplicate_open(self):
        self.monitor.tick()
        self.monitor.tick()
        first = self.monitor.state()
        self.assertEqual(1, first["active_incidents"])
        self.assertEqual("degraded", first["incidents"][0]["peak_status"])
        self.monitor.tick()
        self.monitor.tick()
        state = self.monitor.state()
        self.assertEqual(2, state["active_incidents"])
        gateway = [i for i in state["incidents"] if i["service"] == "API gateway"]
        self.assertEqual(1, len(gateway))
        self.assertEqual("down", gateway[0]["peak_status"])
        self.monitor.tick()
        state = self.monitor.state()
        self.assertEqual(0, state["active_incidents"])
        self.assertEqual(3, len(state["incidents"]))
        self.assertTrue(all(i["closed_at"] and i["current_status"] == "healthy" for i in state["incidents"]))

    def test_availability_and_metric_contract(self):
        for _ in range(5):
            self.monitor.tick()
        gateway = next(s for s in self.monitor.state()["services"] if s["service"] == "API gateway")
        self.assertEqual(60.0, gateway["availability_pct"])
        metrics = self.monitor.metrics()
        self.assertIn('infrawatch_service_sample_availability_percent{service="API gateway",mode="demo"} 60.0', metrics)
        self.assertIn("infrawatch_open_incidents 0", metrics)

    def test_csv_export(self):
        for _ in range(5):
            self.monitor.tick()
        rows = list(csv.DictReader(io.StringIO(self.monitor.incidents_csv())))
        self.assertEqual(3, len(rows))
        self.assertTrue(all(row["closed_at"] for row in rows))

    def test_persistence_and_config_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "db.sqlite3")
            first = Monitor(path)
            first.tick()
            first.tick()
            first.close()
            another = Monitor(path)
            try:
                self.assertEqual(2, another.state()["runs"])
                another.tick()
                self.assertEqual(2, another.state()["active_incidents"])
            finally:
                another.close()
            with self.assertRaises(ValueError):
                Monitor(path, (Service("Other", 80),), mode="local")

    def test_concurrent_monitors_do_not_repeat_a_demo_cycle(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "db.sqlite3")
            first = Monitor(path)
            second = Monitor(path)
            blocker = sqlite3.connect(path)
            ready = [threading.Event(), threading.Event()]
            try:
                blocker.execute("BEGIN IMMEDIATE")

                def trace(index, sql):
                    if sql.startswith(("BEGIN IMMEDIATE", "INSERT INTO runs")):
                        ready[index].set()

                first.db.set_trace_callback(lambda sql: trace(0, sql))
                second.db.set_trace_callback(lambda sql: trace(1, sql))
                with ThreadPoolExecutor(max_workers=2) as workers:
                    jobs = [workers.submit(monitor.tick) for monitor in (first, second)]
                    try:
                        # As duas instâncias devem disputar o bloqueio antes que um ciclo prossiga.
                        self.assertTrue(all(event.wait(2) for event in ready))
                    finally:
                        blocker.rollback()
                    self.assertEqual(sorted(job.result(timeout=5) for job in jobs), [1, 2])
                state = first.state()
                gateway = next(service for service in state["services"] if service["service"] == "API gateway")
                self.assertEqual(gateway["status"], "degraded")
                self.assertEqual(state["active_incidents"], 1)
            finally:
                blocker.close()
                first.close()
                second.close()

    def test_invalid_input(self):
        for name in ("", "=formula", "a\nunsafe", "a" * 65):
            with self.subTest(name=name), self.assertRaises(ValueError):
                Service(name)
        with self.assertRaises(ValueError):
            Service("X", 65536)
        with self.assertRaises(ValueError):
            Monitor(":memory:", (DEMO_SERVICES[0], DEMO_SERVICES[0]))

    def test_local_reachable_port(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            service = Service("Local", sock.getsockname()[1])
            self.assertEqual("healthy", local_tcp_probe(service).status)

    def test_local_unreachable_port(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))  # Socket vinculado explicitamente, mas ainda sem escuta.
            service = Service("Local", sock.getsockname()[1])
            self.assertEqual("down", local_tcp_probe(service).status)


if __name__ == "__main__":
    unittest.main()
