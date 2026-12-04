# Learning guide

Personal documentation review, code walkthrough and an independently implemented change remain pending. Passing generated tests and CI does not establish personal mastery.

Read `app/main.py`, `prometheus/prometheus.yml`, `prometheus/alerts.yml`, the rule tests, Grafana provisioning/dashboard files, `compose.yaml`, then the runtime verifier and workflow.

Prediction exercises:

- Predict which counter series changes for a successful request, a synthetic 500 and an unknown path.
- Predict whether 100 different query strings create 100 time series; identify the cardinality boundary.
- Predict how `lab_service_health` and `up` behave after stopping the application.
- Predict why an alert can remain firing briefly after requests become successful again.
- Predict what happens to counter-based rates after the application process restarts.

Debugging exercises:

- Compare the histogram count, sum and cumulative buckets after controlled requests.
- Query the same expression in Prometheus and through Grafana's datasource proxy.
- Change one alert threshold in a branch and update a rule test only after predicting the new firing time.
- Distinguish a valid provisioning file from a provisioned datasource that can actually query its target.
- Explain why metrics scrapes are excluded from workload counters and why health-check traffic does not dilute the work-route error ratio.

Interview questions:

1. How do counters, gauges and histograms differ?
2. Why use `rate` over a window instead of comparing raw cumulative error counts?
3. Why do unbounded labels create operational risk?
4. What does the alert `for` duration add to the evaluation expression?
5. Why is p95 histogram latency an estimate, and what do bucket boundaries change?
6. What additional controls would a production monitoring/alerting system need?

Reserved independent challenge — **unimplemented**: add a latency SLO/error-budget dashboard and a tested burn-rate alert. Define the objective, eligible-event model, windows and expected failures independently; existing latency charts are not an SLO implementation.
