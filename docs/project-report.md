# Project 056 — Application Monitoring Stack

**Status: Implemented; actual isolated Linux monitoring and recovery verified.** Personal learning remains pending.

The stack combines an instrumented Python HTTP service, Prometheus and Grafana. Fixed route/status labels bound metric cardinality; the service exposes real request counts, synthetic error categories, observed latency histograms and health. A provisioned dashboard presents six useful panels. Two local alert rules cover sustained errors and service unavailability.

The runtime verifier creates only bounded owned traffic, checks real PromQL results, queries through Grafana's datasource, verifies the provisioned dashboard, causes controlled failures, proves alert recovery and cleans the owned stack. Short intervals make the exercise practical on a small machine. All images and Python dependencies are pinned; the app runs nonroot with runtime installers removed.

See [verification.md](verification.md) for actual measured checks and matching CI status and [demo.txt](demo.txt) for sanitized evidence. Native local service/rule checks are not claims of a running container stack. No public endpoint, cloud deployment, real user telemetry, host-log collection, remote paging or paid infrastructure is used.

Limits include single-host synthetic traffic, short laboratory windows, an approximate histogram quantile and no production alert routing/high availability. Current Grafana API compatibility is tied to the pinned version. Scan findings and unavailability must be reported as observed, not hidden.

Personal review, walkthrough and independent practice remain pending. The latency SLO/error-budget/burn-rate challenge is reserved and unimplemented; do not mark Completed.

Evidence-based résumé draft: “Built a local Prometheus/Grafana stack with bounded-cardinality HTTP metrics, provisioned dashboards, tested alert rules, and CI evidence of scraping, alert firing/recovery and scoped teardown.”

Observed results: 18 tests passed with 89.39% application statement coverage; three promtool scenarios/seven alert assertions passed. Real Grafana datasource/dashboard queries, request/histogram metrics, error alert firing/recovery, app outage/recovery and empty runtime cleanup passed. Runtime/development audits found no known vulnerabilities. Trivy retained 229 app, 8 Prometheus and 91 Grafana image findings; Prometheus/Grafana findings have listed fixes, and all counts/scopes are disclosed in verification.md. Image caches are retained on the ephemeral runner.
