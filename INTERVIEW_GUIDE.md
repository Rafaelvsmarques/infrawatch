# Interview and learning guide / Guia de entrevistas

## Core concepts

1. **Reachability vs. SLA.** This program checks whether a TCP connection is accepted. It doesn't inspect HTTP content or measure time-weighted uptime. A degraded service remains reachable in the sample calculation.
2. **Incident lifecycle.** A non-healthy observation opens an incident unless one is already active. A subsequent failure updates it; the peak severity survives. A healthy observation closes it rather than deleting history.
3. **Atomicity and concurrency.** Explain the lock and SQLite transaction: related run, observations and incident transitions are persisted together. The implementation is intentionally single-process.
4. **Monitoring trade-offs.** Too-frequent probes add load and too-slow checks miss brief failures. Alert confirmation windows reduce noise but may delay detection. The default demo demonstrates behavior, not live SLA.
5. **Security.** Why prohibit remote hosts and arbitrary probe payloads? Why are Origin and Host checks not substitutes for authentication? What data might monitoring logs expose?

## Hands-on exercises

- Trace the code from `POST /api/tick` to `Monitor.tick()`, the transaction and the resulting API state.
- Start the loopback test service, check it, stop it and confirm an incident opens. Restart it and confirm the same incident closes. Use a fresh DB for this workflow.
- Modify the synthetic fixture to produce a second degraded check before an outage; predict when the incident opens and when peak severity changes. Add a test.
- Compute sample availability manually for the five-cycle gateway fixture, and explain why the result cannot be used as an SLA.
- Add a configurable consecutive-failure threshold with tests. Decide whether the opening timestamp should represent the first failure or the confirmed incident.
- Use `curl` or an HTTP client to read the metrics and CSV; explain trade-offs between a gauge and a counter.

## Honest portfolio description

**PT:** Projeto de estudo de monitoramento local, desenvolvido com assistência de IA. Implementa sondagens TCP locais, simulação de falhas, persistência SQLite, ciclo de incidentes, painel e exportação de métricas. Testes automatizados executados. Projeto não implantado em produção; em revisão e aprendizagem.

**EN:** AI-assisted local monitoring learning project implementing loopback TCP checks, failure simulation, SQLite persistence, incident lifecycle, dashboard and metric export. Automated tests were run; this is not a production deployment and remains a learning/review project.

Before an interview, run the project independently, explain each module, reproduce a local failure and show a test you wrote or extended yourself.
