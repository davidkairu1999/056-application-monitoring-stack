#!/usr/bin/env python3
"""Informational, bounded scans; scanner failures are never zero-finding results."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.77.0"
ARCHIVE_SHA256 = "c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6"
URL = (
    "https://github.com/aquasecurity/trivy/releases/download/"
    f"v{VERSION}/trivy_{VERSION}_Linux-64bit.tar.gz"
)


def owned_directory(name):
    directory = ROOT / name
    if directory.is_symlink():
        raise RuntimeError(f"refusing symlink directory: {name}")
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.resolve() != directory or not directory.is_dir():
        raise RuntimeError(f"invalid owned directory: {name}")
    return directory


def write_json(path, value):
    if path.is_symlink():
        raise RuntimeError("refusing symlink evidence file")
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def install_trivy(directory):
    """Verify archive bytes, then write only its single regular executable member."""
    deadline = time.monotonic() + 60
    chunks = []
    size = 0
    with urllib.request.urlopen(URL, timeout=15) as response:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > 100 * 1024 * 1024 or time.monotonic() > deadline:
                raise RuntimeError("scanner download exceeded size or time bound")
            chunks.append(chunk)
    archive = b"".join(chunks)
    if hashlib.sha256(archive).hexdigest() != ARCHIVE_SHA256:
        raise RuntimeError("scanner archive SHA-256 mismatch")
    target = directory / "trivy"
    with tarfile.open(fileobj=BytesIO(archive), mode="r:gz") as package:
        member = package.getmember("trivy")
        if not member.isfile() or member.size > 200 * 1024 * 1024:
            raise RuntimeError("unexpected scanner archive member")
        source = package.extractfile(member)
        if source is None:
            raise RuntimeError("scanner executable missing")
        with source, target.open("xb") as destination:
            shutil.copyfileobj(source, destination)
    target.chmod(0o700)
    return target


def local_docker_host():
    context = os.environ.get("P100_DOCKER_CONTEXT", "default")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", context):
        raise RuntimeError("invalid explicit Docker context")
    result = subprocess.run(
        ["docker", "context", "inspect", context, "--format", "{{json .Endpoints.docker.Host}}"],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    host = json.loads(result.stdout)
    if not isinstance(host, str) or not host.startswith("unix:///"):
        raise RuntimeError("scanner requires an explicitly selected local Unix Docker endpoint")
    return host


def finding_counts(report):
    counts = {}
    for result in report.get("Results", []):
        for kind in ("Vulnerabilities", "Misconfigurations"):
            for finding in result.get(kind, []) or []:
                severity = finding.get("Severity", "UNKNOWN")
                counts[severity] = counts.get(severity, 0) + 1
    return counts


def scan(binary, cache, evidence, name, args, timeout):
    output = evidence / f"{name}-scan.json"
    if output.is_symlink():
        raise RuntimeError("refusing symlink scan output")
    # A previous successful report must not be mistaken for this invocation's result.
    output.unlink(missing_ok=True)
    command = [
        str(binary),
        *args,
        "--cache-dir",
        str(cache),
        "--exit-code",
        "0",
        "--timeout",
        f"{timeout - 30}s",
        "--skip-version-check",
        "--disable-telemetry",
        "--format",
        "json",
        "--output",
        str(output),
    ]
    try:
        process = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if process.returncode:
            # Do not publish raw diagnostics, which can contain ambient proxy credentials.
            output.unlink(missing_ok=True)
            return {
                "status": "unavailable",
                "exit_code": process.returncode,
                "error": "scanner failed; DB/network or scan initialization unavailable",
                "diagnostic_sha256": hashlib.sha256(process.stderr.encode()).hexdigest(),
            }
        report = json.loads(output.read_text())
        return {
            "status": "scanned",
            "exit_code": 0,
            "results": len(report.get("Results", [])),
            "findings_by_severity": finding_counts(report),
        }
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        output.unlink(missing_ok=True)
        return {"status": "unavailable", "error": type(error).__name__}


def main():
    evidence = owned_directory("evidence")
    report = {
        "scanner": "Trivy",
        "version": VERSION,
        "archive_sha256": ARCHIVE_SHA256,
        "policy": "informational findings; unavailable scans explicitly reported",
        "config_scope": "Dockerfile; Compose and Prometheus validated separately by native tools",
        "image": {"status": "unavailable", "error": "not attempted"},
        "config": {"status": "unavailable", "error": "not attempted"},
    }
    try:
        project = os.environ.get("P100_PROJECT", "p100-056-local")
        if not re.fullmatch(r"p100-056-[a-z0-9-]{1,40}", project):
            raise RuntimeError("invalid owned project name")
        if os.uname().sysname != "Linux" or os.uname().machine != "x86_64":
            raise RuntimeError("this pinned scanner installer requires Linux amd64")
        tools = owned_directory(".tools")
        cache = owned_directory(".tools/cache")
        with tempfile.TemporaryDirectory(prefix="scan-", dir=tools) as temporary:
            binary = install_trivy(Path(temporary))
            report["config"] = scan(
                binary, cache, evidence, "config", ["config", "Dockerfile"], 180
            )
            host = local_docker_host()
            report["image"] = scan(
                binary,
                cache,
                evidence,
                "image",
                [
                    "image",
                    "--image-src",
                    "docker",
                    "--docker-host",
                    host,
                    "--scanners",
                    "vuln",
                    f"{project}-app:1.0.0",
                ],
                300,
            )
            for name, image in {
                "prometheus": "prom/prometheus:v3.16.0@sha256:"
                "e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06",
                "grafana": "grafana/grafana:13.3.2@sha256:"
                "81556409ba48b2b922e0adb69a2511337d8ba7578f11962eefa6149a2d815101",
            }.items():
                report[name] = scan(
                    binary,
                    cache,
                    evidence,
                    name,
                    [
                        "image",
                        "--image-src",
                        "docker",
                        "--docker-host",
                        host,
                        "--scanners",
                        "vuln",
                        image,
                    ],
                    300,
                )
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.SubprocessError,
        tarfile.TarError,
    ) as error:
        report["setup_error"] = type(error).__name__
        if isinstance(error, RuntimeError):
            report["setup_error"] = str(error)  # Only our fixed, credential-free messages.
    finally:
        write_json(evidence / "scan-status.json", report)
        print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
