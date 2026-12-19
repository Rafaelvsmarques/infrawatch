# Design, rationale and roadmap

## Case study (hypothetical)

A small business help-desk receives complaints of an intermittent order API. A gateway slowdown can precede an outage; the worker and database may also be affected. InfraWatch preserves timestamped observations and groups repeated service failures into one incident. A technician sees the status, exports the record for a postmortem and examines reachability separately from latency. This is a fictional model, not an actual customer deployment.

## Architecture decision records

### ADR-001 — Python standard library + SQLite

Use a single process with stdlib HTTP, SQLite and loopback TCP probes. This makes the project runnable on Windows and basic hardware with no API costs. Trade-off: a teaching MVP rather than a distributed monitoring platform.

### ADR-002 — Explicit bounded local probes

Real probes support explicit TCP ports on 127.0.0.1, with a fixed timeout and a maximum eight services. No URL probing, user-controlled hostname, port discovery, scanning or outbound payload. TCP tests prove reachability only. Synthetic scenario outputs are clearly marked. UI mutation is restricted to a preconfigured check cycle, not arbitrary probe targets.

### ADR-003 — Transactional incident lifecycle

One lock serializes monitoring and reads in one process. A SQLite transaction writes an entire cycle and updates incident state. A partial unique index prevents duplicate active incidents per service. The database rejects a changed service set or demo/local mode to prevent mixing measurements. Incidents retain peak severity and original opening time, while healthy results close them. Observations preserve all transitions.

### ADR-004 — Metric semantics

Reachable means healthy **or** degraded. Sample availability is reachable checks divided by total checks, not time-weighted SLA; uneven intervals, downtime of the monitor and synthetic values may bias it. Gauges report latest latency/reachability and currently open incidents. The dashboard shows at most 100 recent observations and incidents while CSV includes all incidents. No backend data retention limit yet.

## Reproducible validation

Run the tests in README. To manually reproduce the built-in scenario, start a fresh database, run four more checks and inspect the results. Expected outcomes are specified by the fixture: 5 runs, 3 resolved incidents, zero active incidents, gateway sample availability 60%; they are not real business measurements. Run `GET /metrics` after these cycles to inspect the generated metric exposition format.

## Risk register

| Risk | Mitigation in MVP | Remaining risk |
|---|---|---|
| External network exposure | Loopback default, Host/Origin checks, fixed probe hosts | No identity or TLS; not hardened for remote use |
| Unreliable diagnosis | Explicit distinction of TCP vs application health | Root cause not inferred; human inspection required |
| Data growth | SQLite persistence, 100-row dashboards | Add bounded retention/exports before long runs |
| False positive | Time-stamped incident transitions | Single failed check triggers an incident; add configurable confirmation windows |
| Configuration drift | Database signature / unique service names | Manual fresh DB required after changing targets |

## Roadmap / backlog

1. Configurable confirmation windows and alert deduplication policy.
2. Implement allowlisted HTTP/application health checks and per-service thresholds with secure timeout handling.
3. Retention, incident acknowledgments, periodic backfill and migrations.
4. Test an actual Prometheus scrape and create Grafana dashboard JSON; add integration tests.
5. Add authenticated, authorized deployments with TLS and audit policy.
6. Evaluate load, latency overhead and real incident workflows using synthetic service fixtures first.

## Roles and business potential

Relevant: N1/N2 support, infrastructure analyst, junior SRE or observability roles. Demonstrates state-machine reasoning, Python and SQLite, local socket diagnostics, APIs, interpretation of availability, and incident reporting. It does **not** demonstrate operating enterprise observability systems in production.

Possible target audience: small business internal IT and MSPs that need low-cost health visibility. Existing mature alternatives include Uptime Kuma, Zabbix, and Prometheus/Grafana; this MVP is not a feature-equivalent replacement. Validate the operator workflow with synthetic incident exercises before investing in a product. No revenue or market demand is proven. A local proof-of-concept uses no paid services; future hosting, maintenance and support costs would need validation.
