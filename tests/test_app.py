import json
import threading
import urllib.error
import urllib.request

import pytest
from prometheus_client.parser import text_string_to_metric_families

from app.main import Service, make_server


def samples(service, name):
    return [
        sample
        for family in text_string_to_metric_families(service.response("/metrics")[1].decode())
        for sample in family.samples
        if sample.name == name
    ]


def test_success_and_error_metrics():
    service = Service()
    assert service.response("/work?mode=ok")[0] == 200
    assert service.response("/work?mode=error")[0] == 500
    counters = samples(service, "lab_http_requests_total")
    assert next(s.value for s in counters if s.labels == {"route": "work", "status": "2xx"}) == 1
    assert next(s.value for s in counters if s.labels == {"route": "work", "status": "5xx"}) == 1
    assert (
        next(
            s.value
            for s in samples(service, "lab_http_request_duration_seconds_count")
            if s.labels["route"] == "work"
        )
        == 2
    )
    assert (
        next(
            s.value
            for s in samples(service, "lab_http_request_duration_seconds_sum")
            if s.labels["route"] == "work"
        )
        >= 0.02
    )


@pytest.mark.parametrize(
    "path",
    [
        "/work?mode=unknown",
        "/work?mode=",
        "/work?mode=ok&mode=error",
        "/work?name=private",
        "/work?a=1&b=2&c=3&d=4&e=5",
        "/work?mode=" + "x" * 1024,
    ],
)
def test_invalid_inputs(path):
    service = Service()
    status, body, content_type = service.response(path)
    assert status == 400 and "error" in json.loads(body) and content_type == "application/json"


def test_bounded_labels_and_no_request_content():
    service = Service()
    for number in range(40):
        service.response(f"/private-user-{number}?request_id=secret-{number}")
    body = service.response("/metrics")[1].decode()
    assert "private-user" not in body and "request_id" not in body and "secret-" not in body
    counters = samples(service, "lab_http_requests_total")
    assert len(counters) == 9
    assert {s.labels["route"] for s in counters} == {"work", "health", "other"}
    assert {s.labels["status"] for s in counters} == {"2xx", "4xx", "5xx"}


def test_scrapes_excluded_from_workload_metrics():
    service = Service()
    for _ in range(3):
        service.response("/metrics")
    assert sum(s.value for s in samples(service, "lab_http_requests_total")) == 0


def test_health_and_not_found():
    service = Service()
    assert json.loads(service.response("/health")[1]) == {"status": "ok"}
    assert service.response("/missing")[0] == 404
    assert service.response("/health?unexpected=1")[0] == 404
    assert samples(service, "lab_service_health")[0].value == 1


def test_real_http_service_and_metrics():
    service = Service()
    with make_server(port=0, service=service) as server:
        thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urllib.request.urlopen(base + "/work", timeout=2) as response:
                assert json.load(response) == {"result": "ok"}
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(base + "/work?mode=error", timeout=2)
            assert error.value.code == 500
            error.value.close()
            with urllib.request.urlopen(base + "/metrics", timeout=2) as response:
                assert (
                    'lab_http_requests_total{route="work",status="5xx"} 1.0'
                    in response.read().decode()
                )
        finally:
            server.shutdown()
            thread.join(timeout=2)
            assert not thread.is_alive()
