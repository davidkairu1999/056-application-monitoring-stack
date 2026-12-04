# Architecture

```mermaid
flowchart LR
  T[Bounded synthetic traffic / loopback] --> A[Instrumented Python app]
  P[Prometheus / 1 second scrape] -->|metrics| A
  G[Provisioned Grafana] -->|PromQL via datasource| P
  P --> R[Local alert rules / no notification receiver]
  G --> V[Owned Grafana volume]
  P --> D[Owned bounded-retention TSDB volume]
```

`app/main.py` owns the synthetic workload and instrumentation. A custom collector registry avoids unrelated process metrics. A counter records handled requests by fixed route/status categories; a classic histogram records observed application handling time before the socket write. Each successful/error workload sleeps a fixed 10 ms to represent bounded work; the observed histogram uses the actual timer value, not an invented constant. Validation failures are timed too. The service-health gauge reports the running application's own health; Prometheus `up` measures successful scraping and detects disappearance of the process.

The request target is never used as a metric label. Arbitrary routes collapse to `other`, query values never become labels, and the mode accepts only `ok` or `error`. A cardinality test sends distinct synthetic paths and proves the counter still has nine route/status combinations. Prometheus adds only its fixed job/instance labels. Histogram bucket labels come from a fixed list.

Prometheus scrapes and evaluates every second. `ServiceUnavailable` requires five seconds of `up == 0`. `SustainedSyntheticErrors` requires the 15-second work-request error ratio to exceed 25% for five seconds. A small denominator clamp prevents division by zero; no workload or successful-only traffic must not alert. The rules are unit-tested for pending, firing and recovered states. No Alertmanager or notification receiver is configured.

Grafana provisions a fixed-UID datasource and six dashboard panels: availability, total work requests, request rate, error ratio, p95 handling latency and the application health gauge. The runtime verifier reads the actual dashboard from Grafana and sends a real PromQL query through Grafana's datasource proxy. Reading the JSON source alone is not accepted as dashboard verification.

The Compose bridge is unique to the project and all exposed ports are loopback-bound. The app runs as UID 10001 with a read-only root filesystem, all capabilities removed and no-new-privileges. Prometheus and Grafana store data only in their named volumes. Temporary writable paths are bounded tmpfs mounts. No host credentials, private logs or Docker socket are mounted. The generated Grafana secret is excluded from Git and artifacts.

The multistage app build installs hash-locked `prometheus-client`, copies only the runtime environment, applies exact pinned Debian security-package updates, and removes package installers from the runtime image. The three images are digest-pinned. Scan results remain point-in-time evidence; a digest does not eliminate maintenance requirements.

Sources: [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/), [Prometheus HTTP API](https://prometheus.io/docs/prometheus/latest/querying/api/), [Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/). Grafana 13 still supports the legacy `/api` routes used by this pinned local verification harness; they are deprecated and should be migrated during a future Grafana upgrade.

The host verifier disables ambient HTTP proxy handling for loopback requests, including authenticated Grafana API calls, so its generated local credential is sent directly to the owned service.
