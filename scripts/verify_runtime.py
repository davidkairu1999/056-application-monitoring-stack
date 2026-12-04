#!/usr/bin/env python3
"""Actual scraping, Grafana, PromQL, alert firing/recovery and scoped cleanup."""

import base64
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request

from stack import PORT, PROJECT, ROOT, compose, owned_resources, secret, start, stop

APP = f"http://127.0.0.1:{PORT}"
PROM = "http://127.0.0.1:19056"
GRAFANA = "http://127.0.0.1:13056"
LOOPBACK_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
EVIDENCE = ROOT / "evidence"
if EVIDENCE.is_symlink():
    raise RuntimeError("refusing symlink evidence directory")
EVIDENCE.mkdir(exist_ok=True)
report = {"status": "FAIL", "project": PROJECT, "steps": []}


def request(base, path, expected=200, authenticated=False):
    headers = {}
    if authenticated:
        password = (ROOT / ".scratch" / "grafana-admin-password").read_text().strip()
        headers["Authorization"] = (
            "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
        )
    req = urllib.request.Request(base + path, headers=headers)
    try:
        reply = LOOPBACK_HTTP.open(req, timeout=5)
    except urllib.error.HTTPError as error:
        reply = error
    with reply:
        assert reply.status == expected, f"HTTP {path}: {reply.status}, expected {expected}"
        return json.loads(reply.read(1_000_000))


def record(step, result):
    item = {"step": step, "result": result}
    report["steps"].append(item)
    print(json.dumps(item, sort_keys=True), flush=True)


def wait_for(description, predicate, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except (OSError, AssertionError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError(f"deadline exceeded: {description}")


def query(expression, grafana=False):
    path = "/api/v1/query?" + urllib.parse.urlencode({"query": expression})
    response = (
        request(GRAFANA, "/api/datasources/proxy/uid/p100-prometheus" + path, authenticated=True)
        if grafana
        else request(PROM, path)
    )
    assert response["status"] == "success"
    values = response["data"]["result"]
    if len(values) != 1:
        raise ValueError("expected exactly one PromQL sample")
    value = float(values[0]["value"][1])
    assert math.isfinite(value)
    return value


def firing(name):
    alerts = request(PROM, "/api/v1/alerts")["data"]["alerts"]
    return any(
        alert["labels"].get("alertname") == name and alert["state"] == "firing" for alert in alerts
    )


def traffic_until_alert(name, expected, mode, seconds=40):
    deadline = time.monotonic() + seconds
    count = 0
    while time.monotonic() < deadline and count < 160:
        request(APP, "/work?mode=" + mode, expected=500 if mode == "error" else 200)
        count += 1
        if count % 4 == 0 and firing(name) == expected:
            return count
        time.sleep(0.25)
    raise RuntimeError(f"alert {name} did not reach expected state within bounded traffic")


owns_stack = False
try:
    if any(owned_resources().values()):
        raise RuntimeError("verification requires an unused unique project name")
    secret()
    owns_stack = True  # promtool's Compose run can create an owned network/volume.
    compose("config", "--quiet")
    for args in [
        ("check", "config", "/etc/prometheus/prometheus.yml"),
        ("test", "rules", "rule-tests.yml"),
    ]:
        result = compose(
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "/bin/promtool",
            "--workdir",
            "/etc/prometheus",
            "prometheus",
            *args,
            capture=True,
            timeout=180,
        )
        record("promtool " + " ".join(args[:2]), result.stdout.strip())
    start()
    (EVIDENCE / "containers.jsonl").write_text(
        compose("ps", "--format", "json", capture=True).stdout
    )
    wait_for("Prometheus scrape", lambda: query('up{job="p100-app"}') == 1)
    record(
        "real scraping",
        {"up": query('up{job="p100-app"}'), "health_gauge": query("lab_service_health")},
    )
    for _ in range(20):
        request(APP, "/work?mode=ok")
    wait_for(
        "request counter scraped", lambda: query('sum(lab_http_requests_total{route="work"})') >= 20
    )
    record(
        "request/latency metrics",
        {
            "requests": query('sum(lab_http_requests_total{route="work"})'),
            "histogram_count": query('sum(lab_http_request_duration_seconds_count{route="work"})'),
            "histogram_sum_seconds": query(
                'sum(lab_http_request_duration_seconds_sum{route="work"})'
            ),
        },
    )
    assert query('sum(lab_http_request_duration_seconds_count{route="work"})') >= 20
    assert query('sum(lab_http_request_duration_seconds_sum{route="work"})') > 0
    datasource = request(GRAFANA, "/api/datasources/uid/p100-prometheus", authenticated=True)
    assert datasource["type"] == "prometheus" and datasource["url"] == "http://prometheus:9090"
    dashboard = wait_for(
        "provisioned Grafana dashboard",
        lambda: request(GRAFANA, "/api/dashboards/uid/p100-056", authenticated=True),
    )["dashboard"]
    assert dashboard["uid"] == "p100-056" and len(dashboard["panels"]) == 6
    assert query('up{job="p100-app"}', grafana=True) == 1
    record(
        "Grafana provisioned and querying",
        {
            "datasource_uid": datasource["uid"],
            "dashboard_uid": dashboard["uid"],
            "panel_count": len(dashboard["panels"]),
            "proxied_up": 1,
        },
    )
    count = traffic_until_alert("SustainedSyntheticErrors", True, "error")
    ratio = query(
        'sum(rate(lab_http_requests_total{route="work",status="5xx"}[15s])) / '
        'clamp_min(sum(rate(lab_http_requests_total{route="work"}[15s])), 0.001)'
    )
    assert ratio > 0.25
    record(
        "sustained synthetic errors fired",
        {"bounded_requests": count, "error_ratio": ratio, "firing": True},
    )
    count = traffic_until_alert("SustainedSyntheticErrors", False, "ok")
    record("error alert recovery", {"bounded_requests": count, "firing": False})
    compose("stop", "--timeout", "10", "app")
    wait_for("service unavailable firing", lambda: firing("ServiceUnavailable"), seconds=40)
    assert query('up{job="p100-app"}') == 0
    record("controlled service outage", {"up": 0, "ServiceUnavailable": "firing"})
    compose("start", "app")
    wait_for(
        "healthy app and resolved availability alert",
        lambda: query('up{job="p100-app"}') == 1 and not firing("ServiceUnavailable"),
    )
    record("service recovery", {"up": 1, "ServiceUnavailable": "resolved"})
    report["functional_checks"] = "PASS"
finally:
    try:
        if owns_stack:
            stop(destroy=True)
            remaining = owned_resources()
            assert not any(remaining.values()), "owned resources remain"
            record("owned resource cleanup", remaining)
            if report.get("functional_checks") == "PASS":
                report["status"] = "PASS"
    finally:
        (EVIDENCE / "runtime.json").write_text(json.dumps(report, indent=2) + "\n")
