"""Local-only HTTP dashboard and read-only observability endpoints."""
from __future__ import annotations

import argparse
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

from .core import DEMO_SERVICES, Monitor, Service

PAGE = Path(__file__).with_name("dashboard.html")


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, monitor):
        self.monitor = monitor
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "InfraWatch/0.1"
    sys_version = ""

    def send_content(self, status, content, content_type, *, attachment=False):
        if isinstance(content, str):
            content = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="incidents.csv"')
        self.end_headers()
        self.wfile.write(content)

    def json(self, status, data):
        self.send_content(status, json.dumps(data, ensure_ascii=False), "application/json; charset=utf-8")

    def trusted_host(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.trusted_host():
            self.json(403, {"error": "Use the loopback address with the configured port"})
            return
        if self.path == "/":
            self.send_content(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self.json(200, self.server.monitor.state())
        elif self.path == "/metrics":
            self.send_content(200, self.server.monitor.metrics(), "text/plain; version=0.0.4; charset=utf-8")
        elif self.path == "/api/incidents.csv":
            self.send_content(200, self.server.monitor.incidents_csv(), "text/csv; charset=utf-8", attachment=True)
        else:
            self.json(404, {"error": "Not found"})

    def do_POST(self):
        if not self.trusted_host():
            self.json(403, {"error": "Untrusted host"})
            return
        if self.path != "/api/tick":
            self.json(404, {"error": "Not found"})
            return
        # Uma página de outra origem não consegue enviar o cabeçalho personalizado sem preflight,
        # e não habilitamos CORS. Rejeite também origens externas de forma explícita.
        origin = self.headers.get("Origin")
        host = self.headers["Host"]
        if self.headers.get("X-InfraWatch-Action") != "run-checks" or (origin and origin != f"http://{host}"):
            self.json(403, {"error": "Missing action header or untrusted origin"})
            return
        if self.headers.get("Content-Length", "0") != "0" or self.headers.get("Transfer-Encoding"):
            self.json(400, {"error": "Request body must be empty"})
            return
        self.json(200, {"run_id": self.server.monitor.tick()})

    def log_message(self, format, *args):
        logging.getLogger("infrawatch.http").info(json.dumps({"event": "http", "message": format % args}))


def parse_service(value):
    try:
        name, port = value.rsplit(":", 1)
        return Service(name, int(port))
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"Expected NAME:PORT ({exc})") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local-first infrastructure monitoring laboratory")
    parser.add_argument("--db", default="infrawatch.sqlite3", help="SQLite file path")
    parser.add_argument("--port", type=int, default=8080, help="Dashboard TCP port")
    parser.add_argument("--interval", type=int, default=0, help="Automatic checks in seconds; 0 = manual")
    parser.add_argument("--service", action="append", type=parse_service, help="Local TCP service NAME:PORT (repeat up to 8); disables synthetic demo")
    parser.add_argument("--host", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1",
                        help="Use 0.0.0.0 only in an isolated container with loopback-only published port")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("Port must be 1..65535")
    if args.interval and not 5 <= args.interval <= 3600:
        parser.error("Interval must be 0 or 5..3600 seconds")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    services = tuple(args.service) if args.service else DEMO_SERVICES
    try:
        monitor = Monitor(args.db, services, mode="local" if args.service else "demo")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    stop = Event()
    thread = None
    server = None
    try:
        server = DashboardServer((args.host, args.port), monitor)
        monitor.tick()
        if args.interval:
            def poll():
                while not stop.wait(args.interval):
                    monitor.tick()
            thread = Thread(target=poll, daemon=True)
            thread.start()
        print(f"InfraWatch ({monitor.mode}): http://127.0.0.1:{args.port}", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if thread:
            thread.join()
        if server:
            server.server_close()
        monitor.close()
