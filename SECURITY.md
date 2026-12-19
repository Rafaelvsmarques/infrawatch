# Security

InfraWatch 0.1 is a trusted-workstation teaching prototype, not a production monitoring system.

- Default HTTP bind: 127.0.0.1, with strict loopback Host checks. Use 0.0.0.0 only within an isolated container whose host port is published exclusively on loopback.
- No arbitrary network targets: real checks use 127.0.0.1 and explicitly configured ports only; a fixed connection timeout and eight-service limit bound a cycle.
- Parameterized SQL queries and validated names/ports; database signatures prohibit mixing observation populations.
- API rejects request bodies on mutation, foreign Origin, untrusted Host and missing action header. It does not enable CORS; dashboard uses textContent for record display. These controls do not authenticate local users.
- No credentials, paid services, customer information or case records in demo.
- The monitoring process can reveal configured port status to any trusted local process accessing the interface. SQLite and reports are local plaintext files. Apply OS file permissions and avoid sharing real operational records.
- The standard-library HTTP server has no robust network rate limiting or authentication. No remote or multi-user deployment until hardened. Keep Python patched.
- Report vulnerabilities privately to the maintainer through a suitable GitHub private channel, if enabled; do not publish secrets or real service observations in issues.

Política em português: protótipo de laboratório local confiável, sem autenticação ou TLS. Não exponha à internet. Configure somente serviços próprios em 127.0.0.1, mantenha arquivos SQLite e relatórios privados e evite dados reais em demonstrações públicas.
