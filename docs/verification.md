# Verification record

The authoring Mac is arm64 with 8 GB RAM and Python 3.12.2. Docker is absent locally. Native application HTTP and promtool checks are separate from real containerized Prometheus/Grafana runtime verification, which must pass in CI before this release is classified Implemented.

## Required runtime evidence

- Compose configuration validation and pinned-image `promtool check config` / `promtool test rules`.
- Actual healthy container startup and a successfully scraped `up` sample.
- Real work-request counters and positive latency histogram count/sum from PromQL.
- Actual Grafana datasource/dashboard lookup and a successful proxied PromQL query.
- Sustained bounded synthetic failures produce an error ratio above 25% and a firing alert; successful traffic resolves it.
- Stopping only the owned app produces `up=0` and the availability alert; restarting resolves the alert and restores `up=1`.
- Final container/network/volume inventories for the unique Compose project are empty.

The verifier writes `PASS` only after functional checks and cleanup succeed. It writes failure evidence even if teardown fails. Generated credentials and Grafana databases are never copied into evidence. The separate final inventory is read-only and never deletes a colliding unrelated resource.

Trivy 0.77.0 runs bounded Dockerfile configuration and application/Prometheus/Grafana image scans. Findings are recorded without suppression; database/network/scanner failure is explicitly marked unavailable. No scan success or zero-finding result is claimed before actual execution. Dependency audits cover the exact locked Python runtime package separately.

## Limitations

This is local synthetic traffic with short demonstration windows, bounded retention and no production paging. The app's latency timer measures handling before socket output, not end-to-end user latency. Native rule-unit tests prove expression behavior on supplied series, not scraping or dashboard operation. Grafana legacy API endpoints are deprecated in version 13, although retained by this pinned version.

## Executed local results — 2026-12-03

- Hash-locked Python installation, Ruff lint/format and dependency consistency checks passed.
- Python tests: **18 passed**; measured application line coverage **89.39%** (59/66). The seven unmeasured lines are the CLI startup block.
- Real native loopback HTTP returned 200/500/400 for expected synthetic cases; exported counts, histogram data and health were observed; server thread stopped cleanly.
- Native promtool **3.16.0**: **3 rule-test scenarios / 7 alert-state assertions passed**, covering two alert rules. Its official Darwin arm64 archive SHA-256 was verified as `f7c71b553316f822bdd860a3ea527ebefb2f8e944e5b7dfd419ae2653cf3ba01`. This is a rule-unit check, not a running Prometheus server.
- Production dependency audit: **0 known vulnerabilities** among 1 locked distribution(s) with pip-audit 2.10.1.
- Actual Compose stack, scraping, Grafana, live alerts and image/configuration scans: pending isolated Linux CI; no local Docker success claimed.

Additional prepublication tooling check: all 34 locked development distributions audited with zero known vulnerabilities; `pip check` passed. CI repeats both the runtime and development audits.
