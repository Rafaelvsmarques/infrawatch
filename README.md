# InfraWatch

**Local infrastructure observability laboratory | Laboratório local de observabilidade de infraestrutura**

[Início rápido](#início-rápido-português) · [English](#quick-start-english) · [Arquitetura](#architecture--arquitetura) · [CI](https://github.com/Rafaelvsmarques/infrawatch/actions)

A runnable, dependency-free MVP for investigating service outages, degradation and recovery. Designed for IT support and infrastructure learners; all default demo observations are synthetic.

## Quick start (English)

Requirements: Python 3.11+ (validated on Python 3.12). No account, network credentials, package installation or paid API.

```bash
python -m infrawatch
```

Open http://127.0.0.1:8080. The first synthetic scenario runs automatically. Select **Run checks now** to advance through degradation, outage and recovery across five check cycles. The next five-cycle scenario repeats; observations are persisted to SQLite.

- Dashboard: current status, latency, sampled availability, open incidents and logs.
- Incident lifecycle: one open incident per unhealthy service; severity can escalate; recovery closes it.
- Diagnostics: distinguish a simulated timeout/degradation from recovery; timestamps and findings are retained.
- **Export incidents CSV** downloads report; **Prometheus metrics** returns a compatible text exposition.
- `--interval 10` enables periodic checks (seconds, minimum five).
- `--db another.sqlite3` chooses a fresh database.

### Optional real checks

Explicitly named **localhost-only TCP** ports are supported. Start a known local test service in a second terminal (for example Python's HTTP server):

```bash
python -m http.server 8000 --bind 127.0.0.1
```

Then start InfraWatch in another terminal with a different database:

```bash
python -m infrawatch --db local.sqlite3 --service LocalWeb:8000 --interval 10
```

Stop the test service to observe an incident; restart it to recover. The probe limits connections to 127.0.0.1, one connection per configured service per cycle, with a 0.75-second timeout. No arbitrary URLs, hosts, payloads or discovery are accepted. Local TCP reachability is **not** HTTP or application correctness.

### API and metric endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Dashboard |
| GET | `/api/state` | JSON status, sampled availability, incidents, latest 100 observation logs |
| POST | `/api/tick` | Trigger one set of checks; requires header `X-InfraWatch-Action: run-checks` and an empty body |
| GET | `/metrics` | Prometheus text exposition (gauge metric units in names) |
| GET | `/api/incidents.csv` | Export all recorded incidents |

```bash
curl http://127.0.0.1:8080/api/state
curl -X POST -H "X-InfraWatch-Action: run-checks" http://127.0.0.1:8080/api/tick
curl http://127.0.0.1:8080/metrics
```

Windows PowerShell may alias curl; use `curl.exe` instead. Prometheus scrape configuration (Prometheus on the same host, not in a separate container):

```yaml
scrape_configs:
  - job_name: infrawatch
    static_configs:
      - targets: ['127.0.0.1:8080']
```

Exposition is implemented and tested; connecting an actual Prometheus/Grafana instance has not been validated.

## Início rápido (Português)

Pré-requisito: Python 3.11+ (validado no 3.12), sem dependências externas. Execute:

```bash
python -m infrawatch
```

Abra http://127.0.0.1:8080. O botão **Run checks now** avança o cenário sintético de cinco ciclos. O painel apresenta latência, status dos serviços, incidentes abertos, disponibilidade amostral e histórico. Exporte incidentes por **Export incidents CSV** ou consulte métricas compatíveis com Prometheus em **Prometheus metrics**.

Para testes **reais** de conectividade local TCP, abra um serviço de teste em outra janela com `python -m http.server 8000 --bind 127.0.0.1`. Depois execute `python -m infrawatch --db local.sqlite3 --service LocalWeb:8000 --interval 10`. Interromper e reiniciar o serviço local demonstra abertura e encerramento de incidentes reais. A configuração permite até oito portas locais explícitas; não é um scanner de rede. Um banco novo é necessário ao alterar o modo ou serviços.

### Testes / Tests

```bash
python -m unittest discover -s tests -v
```

Validated: **16 tests passed** with Python 3.12.16 in the development environment. Unit tests exercise synthetic scenarios, incident transitions, availability, CSV, persistence, configuration guards and local TCP connections. HTTP integration tests run an ephemeral loopback server and check endpoint response and request security. No coverage or throughput claims.

### Container (optional / opcional)

```bash
docker compose up --build
```

Published on loopback only; data kept in a named volume. Docker setup is supplied but was not executed in the development environment. Use native Python for real host TCP checks; container loopback is its own network namespace.

### Architecture / Arquitetura

```mermaid
flowchart LR
  U[Browser dashboard] -->|HTTP JSON| H[Bounded HTTP server]
  H --> M[Monitor engine]
  M --> D[Deterministic simulation]
  M --> T[Local-only TCP probe]
  M --> S[(SQLite runs / incidents)]
  H --> P[Prometheus metrics]
  H --> C[CSV report]
```

- [Design and business case / Projeto e caso de uso](docs/DESIGN.md)
- [Security policy / Política de segurança](SECURITY.md)
- [AI usage disclosure / Uso de IA](AI_USAGE.md)
- [Interview and learning guide / Guia de entrevista](INTERVIEW_GUIDE.md)

**Limitations / Limitações:** sample reachability does not equal time-weighted uptime or a real SLA. No application-level HTTP validation, production-grade authentication, distributed collection, high availability, telemetry retention or external notification system. UI alerts are on-screen incidents, not email/SMS alerts. Intended only for trusted local development; use synthetic data unless monitoring your own local service. / Disponibilidade amostral não corresponde ao SLA em produção. Sem autenticação, retenção de telemetria, alta disponibilidade ou sistema externo de notificações. Alertas são incidentes no painel, não e-mail/SMS. Uso restrito a desenvolvimento local confiável.

**Evolução aberta / Open enhancement:** [integração com Prometheus — issue #1](https://github.com/Rafaelvsmarques/infrawatch/issues/1). A exposição de métricas já existe; a integração externa precisa de validação específica.

### Validação de scrape local

[validate_scrape.py](validate_scrape.py) executa um teste HTTP real em porta efêmera de loopback, verificando cinco ciclos, métricas, incidente e recuperação. `python validate_scrape.py` — 1 teste local aprovado. [prometheus.local.yml](prometheus.local.yml) fornece configuração local; com o binário Prometheus previamente instalado e InfraWatch em 127.0.0.1:8080, use `prometheus --config.file=prometheus.local.yml --web.listen-address=127.0.0.1:9090`. O motor Prometheus não estava disponível neste ambiente, portanto não houve teste de ingestão pelo motor; a issue #1 continua aberta.
