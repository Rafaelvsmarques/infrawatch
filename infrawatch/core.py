"""Bounded probes, persisted observations, and incident lifecycle."""
from __future__ import annotations

import csv
import io
import json
import logging
import re
import socket
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone

LOGGER = logging.getLogger("infrawatch")
STATUSES = ("healthy", "degraded", "down")
SEVERITY = {"healthy": 0, "degraded": 1, "down": 2}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}\Z")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class Service:
    name: str
    port: int | None = None

    def __post_init__(self):
        if not NAME.fullmatch(self.name):
            raise ValueError("Service name must start with a letter/number and use up to 64 safe characters")
        if self.port is not None and not 1 <= self.port <= 65535:
            raise ValueError("Port must be 1..65535")


@dataclass(frozen=True)
class Result:
    status: str
    latency_ms: float
    detail: str


DEMO_SERVICES = (Service("API gateway"), Service("Order worker"), Service("Database"))
# Um ciclo de demonstração cobre normalidade, degradação, indisponibilidade e recuperação.
DEMO_SCENARIOS = (
    (("healthy", 32, "Synthetic response within budget"),
     ("healthy", 56, "Synthetic worker ready"),
     ("healthy", 12, "Synthetic database ready")),
    (("degraded", 410, "Synthetic gateway latency above budget"),
     ("healthy", 65, "Synthetic worker ready"),
     ("healthy", 20, "Synthetic database ready")),
    (("down", 800, "Synthetic gateway timeout"),
     ("degraded", 350, "Synthetic queue processing delay"),
     ("healthy", 18, "Synthetic database ready")),
    (("down", 800, "Synthetic gateway timeout"),
     ("healthy", 48, "Synthetic worker recovered"),
     ("down", 800, "Synthetic database unavailable")),
    (("healthy", 43, "Synthetic gateway recovered"),
     ("healthy", 53, "Synthetic worker ready"),
     ("healthy", 16, "Synthetic database recovered")),
)


def demo_probe(service: Service, cycle: int) -> Result:
    idx = DEMO_SERVICES.index(service)
    return Result(*DEMO_SCENARIOS[(cycle - 1) % len(DEMO_SCENARIOS)][idx])


def local_tcp_probe(service: Service, *, timeout: float = 0.75, budget_ms: float = 250) -> Result:
    """Connect only to 127.0.0.1; no hostnames, payloads, or network scanning."""
    if service.port is None:
        raise ValueError("Local probe requires an explicit TCP port")
    start = time.monotonic()
    try:
        with socket.create_connection(("127.0.0.1", service.port), timeout=timeout):
            pass
    except OSError as exc:
        latency = (time.monotonic() - start) * 1000
        return Result("down", round(latency, 2), f"TCP unavailable ({type(exc).__name__}); inspect local service")
    latency = round((time.monotonic() - start) * 1000, 2)
    if latency > budget_ms:
        return Result("degraded", latency, "TCP connection exceeded latency budget")
    return Result("healthy", latency, "TCP connection accepted; application health is not verified")


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS settings(mode TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    service TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('healthy', 'degraded', 'down')),
    latency_ms REAL NOT NULL CHECK(latency_ms >= 0),
    detail TEXT NOT NULL,
    UNIQUE(run_id, service)
);
CREATE TABLE IF NOT EXISTS incidents(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    closed_at TEXT,
    current_status TEXT NOT NULL CHECK(current_status IN ('degraded','down','healthy')),
    peak_status TEXT NOT NULL CHECK(peak_status IN ('degraded','down')),
    detail TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_incident
ON incidents(service) WHERE closed_at IS NULL;
CREATE INDEX IF NOT EXISTS by_service ON observations(service,id);
"""


class Monitor:
    def __init__(self, database: str, services: tuple[Service, ...] = DEMO_SERVICES, *, mode: str = "demo"):
        if mode not in ("demo", "local"):
            raise ValueError("Unknown monitor mode")
        if not services or len(services) > 8 or len({s.name for s in services}) != len(services):
            raise ValueError("Provide 1..8 uniquely named services")
        if mode == "demo" and any(service not in DEMO_SERVICES for service in services):
            raise ValueError("Demo mode accepts built-in services only")
        if mode == "local" and any(service.port is None for service in services):
            raise ValueError("Local mode requires TCP ports")
        self.services = services
        self.mode = mode
        self.lock = threading.Lock()
        self.db = sqlite3.connect(database, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.executescript(SCHEMA)
            # Não misture observações fictícias e locais nem altere a lista de serviços
            # sem escolher explicitamente outro banco de dados.
            signature = json.dumps([mode, [(s.name, s.port) for s in services]])
            old = self.db.execute("SELECT mode FROM settings LIMIT 1").fetchone()
            if old and old["mode"] != signature:
                raise ValueError("Database was created for a different service configuration. Use a new database path.")
            if old is None:
                with self.db:
                    self.db.execute("INSERT INTO settings(mode) VALUES(?)", (signature,))
        except Exception:
            self.db.close()
            raise

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def tick(self) -> int:
        """Probe each configured service exactly once and persist one atomic run."""
        log_entries = []
        with self.lock:
            with self.db:
                # O lock Python protege apenas esta instância. Reserve também a escrita
                # no SQLite antes de calcular o ciclo, para não repetir um cenário.
                self.db.execute("BEGIN IMMEDIATE")
                cycle = self.db.execute("SELECT COALESCE(MAX(id),0)+1 FROM runs").fetchone()[0]
                checked_at = utc_now()
                run_id = self.db.execute("INSERT INTO runs(checked_at) VALUES(?)", (checked_at,)).lastrowid
                for service in self.services:
                    result = demo_probe(service, cycle) if self.mode == "demo" else local_tcp_probe(service)
                    self.db.execute(
                        "INSERT INTO observations(run_id,service,status,latency_ms,detail) VALUES(?,?,?,?,?)",
                        (run_id, service.name, result.status, result.latency_ms, result.detail),
                    )
                    incident = self.db.execute(
                        "SELECT * FROM incidents WHERE service=? AND closed_at IS NULL", (service.name,)
                    ).fetchone()
                    if result.status == "healthy":
                        if incident:
                            self.db.execute(
                                "UPDATE incidents SET closed_at=?,updated_at=?,current_status='healthy',detail=? WHERE id=?",
                                (checked_at, checked_at, result.detail, incident["id"]),
                            )
                    elif incident:
                        peak = max((incident["peak_status"], result.status), key=SEVERITY.__getitem__)
                        self.db.execute(
                            "UPDATE incidents SET updated_at=?,current_status=?,peak_status=?,detail=? WHERE id=?",
                            (checked_at, result.status, peak, result.detail, incident["id"]),
                        )
                    else:
                        self.db.execute(
                            "INSERT INTO incidents(service,opened_at,updated_at,current_status,peak_status,detail) VALUES(?,?,?,?,?,?)",
                            (service.name, checked_at, checked_at, result.status, result.status, result.detail),
                        )
                    log_entries.append({"event": "probe", "run_id": run_id, "mode": self.mode,
                                        "at": checked_at, "service": service.name, **result.__dict__})
        for entry in log_entries:
            LOGGER.info(json.dumps(entry, ensure_ascii=False))
        return run_id

    def state(self) -> dict:
        with self.lock:
            rows = self.db.execute("""
                SELECT o.service, o.status, o.latency_ms, o.detail, r.checked_at, o.run_id
                FROM observations o JOIN runs r ON o.run_id=r.id
                WHERE o.run_id=(SELECT MAX(id) FROM runs) ORDER BY o.service
            """).fetchall()
            counts = self.db.execute("""
                SELECT service, COUNT(*) checks,
                    SUM(CASE WHEN status != 'down' THEN 1 ELSE 0 END) reachable
                FROM observations GROUP BY service
            """).fetchall()
            availability = {r["service"]: round(100 * r["reachable"] / r["checks"], 2) for r in counts}
            incidents = self.db.execute("SELECT * FROM incidents ORDER BY id DESC LIMIT 100").fetchall()
            logs = self.db.execute("""
                SELECT r.checked_at,o.run_id,o.service,o.status,o.latency_ms,o.detail
                FROM observations o JOIN runs r ON o.run_id=r.id ORDER BY o.id DESC LIMIT 100
            """).fetchall()
            active = self.db.execute("SELECT COUNT(*) FROM incidents WHERE closed_at IS NULL").fetchone()[0]
            total = self.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        services = [dict(r, availability_pct=availability[r["service"]]) for r in rows]
        return {"mode": self.mode, "runs": total, "active_incidents": active, "services": services,
                "incidents": [dict(i) for i in incidents], "logs": [dict(l) for l in logs]}

    def metrics(self) -> str:
        state = self.state()
        lines = [
            "# HELP infrawatch_service_reachable Reachability at the last check (1 or 0).",
            "# TYPE infrawatch_service_reachable gauge",
        ]
        labels = lambda service: f'{{service="{service["service"]}",mode="{self.mode}"}}'
        for service in state["services"]:
            lines.append(f"infrawatch_service_reachable{labels(service)} {int(service['status'] != 'down')}")
        lines += ["# HELP infrawatch_service_latency_milliseconds Last check latency.",
                  "# TYPE infrawatch_service_latency_milliseconds gauge"]
        for service in state["services"]:
            lines.append(f"infrawatch_service_latency_milliseconds{labels(service)} {service['latency_ms']}")
        lines += ["# HELP infrawatch_service_sample_availability_percent Reachable checks over all checks.",
                  "# TYPE infrawatch_service_sample_availability_percent gauge"]
        for service in state["services"]:
            lines.append(f"infrawatch_service_sample_availability_percent{labels(service)} {service['availability_pct']}")
        lines += ["# HELP infrawatch_open_incidents Current number of open incidents.",
                  "# TYPE infrawatch_open_incidents gauge",
                  f"infrawatch_open_incidents {state['active_incidents']}"]
        return "\n".join(lines) + "\n"

    def incidents_csv(self) -> str:
        fields = ("id", "service", "opened_at", "updated_at", "closed_at", "current_status", "peak_status", "detail")
        with self.lock:
            rows = self.db.execute("SELECT * FROM incidents ORDER BY id").fetchall()
        report = io.StringIO()
        writer = csv.DictWriter(report, fieldnames=fields)
        writer.writeheader()
        writer.writerows(dict(row) for row in rows)
        return report.getvalue()
