# Project 056 — Application Monitoring Stack

A working local observability laboratory: an instrumented Python HTTP service, Prometheus scraping and alert rules, and a provisioned six-panel Grafana dashboard. The verifier creates bounded synthetic traffic, observes real counters/error rates/latency histograms, verifies Grafana queries through its datasource, triggers both alerts, proves recovery, and removes its owned containers/network/volumes.

**Implemented and verified on isolated Ubuntu CI:** 18 tests, native rule checks, real scraping/PromQL/Grafana, both alert failures and recoveries, and empty container/network/volume cleanup. Retained third-party image findings are disclosed in [verification](docs/verification.md).

## Setup and run

Prerequisites: Python 3.12 and Docker Engine with Compose v2 using a local Unix-socket context. The authoring Mac has no Docker; actual stack verification runs in an isolated Ubuntu GitHub Actions job. Pinned image manifests support Linux arm64/amd64.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
.venv/bin/python scripts/stack.py start
```

| Component | Loopback address |
| --- | --- |
| Synthetic application | `http://127.0.0.1:18056/health` |
| Prometheus queries and local alerts | `http://127.0.0.1:19056` |
| Grafana dashboard | `http://127.0.0.1:13056/d/p100-056` |

Grafana's username is `admin`; its disposable generated password is in the ignored `.scratch/grafana-admin-password` file. Read that file privately when logging in; never paste it into documentation, shared logs or artifacts. The file is readable inside the nonroot Grafana container while its host parent is mode 0700. The verifier reads it internally without printing it. Analytics, update checks, plugin preinstallation, anonymous access and Grafana alert delivery are disabled. Prometheus alerts remain local; there is no Alertmanager, email or paging configuration.

Generate a few synthetic requests while watching the dashboard:

```sh
curl --max-time 3 'http://127.0.0.1:18056/work?mode=ok'
curl --max-time 3 'http://127.0.0.1:18056/work?mode=error'
curl --max-time 3 'http://127.0.0.1:18056/metrics'
```

`mode=error` deliberately returns HTTP 500 for a synthetic operation. No host logs, real user traffic, request bodies, secrets or unique identifiers enter metric labels. The only route labels are `work`, `health`, `other`; status labels are `2xx`, `4xx`, `5xx`. Metrics scrapes do not inflate workload counters.

## Verify and clean up

```sh
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest --cov=app --cov-report=term-missing
.venv/bin/pip-audit -r requirements.txt
# Use an unused name and stop any interactive stack occupying the same ports first:
P100_PROJECT=p100-056-check .venv/bin/python scripts/verify_runtime.py
.venv/bin/python scripts/stack.py stop
# Explicitly remove this project's saved Prometheus/Grafana data:
.venv/bin/python scripts/stack.py destroy
```

`stop` retains named volumes; `destroy` removes them. Keep the generated password while retaining Grafana's volume, since the database remembers its initial admin credential. Remove the password file only after destroying that owned volume. No global Docker prune occurs; image caches remain available to Docker.

The explicit Docker context defaults to `default`; set `P100_DOCKER_CONTEXT=desktop-linux` for that local Desktop context if needed. Remote/non-Unix endpoints are refused. No global context changes, socket mounts or privileged application containers are used. Published ports bind only loopback. The combined memory limits are 128 MiB app + 256 MiB Prometheus + 384 MiB Grafana. Run one infrastructure stack at a time.

The [CI workflow](.github/workflows/verify.yml) executes the image's real `promtool` config/rule tests, the complete HTTP/PromQL/Grafana/alert lifecycle, dependency auditing and bounded scans of the application, Prometheus and Grafana images. It uploads sanitized evidence without credentials, TSDB contents or Grafana databases. See [verification](docs/verification.md) for actual results and remaining runtime gates.

## Documentation

- [Architecture and design decisions](docs/architecture.md)
- [Actual verification record](docs/verification.md)
- [Sanitized demonstration](docs/demo.txt)
- [Learning guide](docs/learning-guide.md)
- [Project report](docs/project-report.md)

The short scrape/evaluation windows are a bounded learning demonstration, not a production alert policy. No cloud resources or production monitoring are configured. The independent latency SLO/error-budget dashboard and burn-rate alert challenge remains **unimplemented**; personal learning verification remains pending.
