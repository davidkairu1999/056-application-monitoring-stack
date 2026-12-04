"""Instrumented synthetic HTTP service with a fixed, bounded metric vocabulary."""

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram
from prometheus_client.exposition import generate_latest

ROUTES = ("work", "health", "other")
STATUSES = ("2xx", "4xx", "5xx")


class Service:
    def __init__(self):
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "lab_http_requests_total",
            "Handled requests excluding metrics scrapes",
            ["route", "status"],
            registry=self.registry,
        )
        self.latency = Histogram(
            "lab_http_request_duration_seconds",
            "Application handling time before socket write",
            ["route"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 1.0),
            registry=self.registry,
        )
        self.health = Gauge(
            "lab_service_health", "Application's own health while running", registry=self.registry
        )
        self.health.set(1)
        for route in ROUTES:
            self.latency.labels(route)
            for status in STATUSES:
                self.requests.labels(route, status)

    def response(self, path):
        started = time.perf_counter()
        parsed = urlsplit(path)
        if parsed.path == "/metrics" and not parsed.query:
            return 200, generate_latest(self.registry), CONTENT_TYPE_LATEST
        route = {"/work": "work", "/health": "health"}.get(parsed.path, "other")
        if len(path) > 1024:
            status, body = 400, {"error": "request target too long"}
        elif route == "health" and not parsed.query:
            status, body = 200, {"status": "ok"}
        elif route == "work":
            try:
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=4)
            except ValueError:
                query = {"invalid": [""]}
            modes = query.get("mode", ["ok"])
            if set(query) - {"mode"} or len(modes) != 1 or modes[0] not in {"ok", "error"}:
                status, body = 400, {"error": "mode must be one of ok or error"}
            else:
                # A fixed, bounded synthetic operation gives the histogram real observed latency.
                time.sleep(0.01)
                status = 500 if modes[0] == "error" else 200
                body = {"result": "synthetic error" if status == 500 else "ok"}
        else:
            status, body = 404, {"error": "not found"}
        self.requests.labels(route, f"{status // 100}xx").inc()
        self.latency.labels(route).observe(time.perf_counter() - started)
        return status, json.dumps(body).encode(), "application/json"


def make_server(host="127.0.0.1", port=8000, service=None):
    service = service or Service()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status, body, content_type = service.response(self.path)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *_args):
            pass

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with make_server(args.host, args.port) as server:
        print(json.dumps({"host": args.host, "port": server.server_port}), flush=True)
        server.serve_forever(poll_interval=0.1)
