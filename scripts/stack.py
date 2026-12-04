#!/usr/bin/env python3
"""Bounded operations on this project's uniquely named Compose resources only."""

import argparse
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = os.environ.get("P100_PROJECT", "p100-056-local")
if not re.fullmatch(r"p100-056-[a-z0-9-]{1,40}", PROJECT):
    raise SystemExit(
        "P100_PROJECT must start p100-056- and use 1–40 lowercase letters/digits/hyphens"
    )
PORT = os.environ.get("P100_PORT", "18056")
if not PORT.isdigit() or not 1024 <= int(PORT) <= 65535:
    raise SystemExit("P100_PORT must be an unprivileged TCP port")
ENV = {**os.environ, "P100_PROJECT": PROJECT, "P100_PORT": PORT}
CONTEXT = os.environ.get("P100_DOCKER_CONTEXT", "default")
if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", CONTEXT):
    raise SystemExit("invalid explicit Docker context")
DOCKER = ["docker", "--context", CONTEXT]
_context_checked = False


def verify_context():
    global _context_checked
    if not _context_checked:
        endpoint = subprocess.run(
            [*DOCKER, "context", "inspect", CONTEXT, "--format", "{{.Endpoints.docker.Host}}"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        ).stdout.strip()
        if not endpoint.startswith("unix:///"):
            raise RuntimeError("refusing nonlocal Docker context; select a Unix-socket context")
        _context_checked = True


def compose(*args, timeout=180, capture=False):
    verify_context()
    return subprocess.run(
        [
            *DOCKER,
            "compose",
            "--project-name",
            PROJECT,
            "--file",
            str(ROOT / "compose.yaml"),
            *args,
        ],
        cwd=ROOT,
        env=ENV,
        check=True,
        text=True,
        capture_output=capture,
        timeout=timeout,
    )


def secret():
    scratch = ROOT / ".scratch"
    if scratch.is_symlink():
        raise RuntimeError("refusing symlink scratch directory")
    scratch.mkdir(mode=0o700, exist_ok=True)
    if scratch.stat().st_mode & 0o077:
        raise RuntimeError("scratch directory must be private to the current user")
    target = scratch / "grafana-admin-password"
    if target.is_symlink():
        raise RuntimeError("refusing symlink secret")
    if not target.exists():
        # Readable by UID 472 in the Grafana container; parent remains mode 0700.
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o444)
        os.fchmod(fd, 0o444)
        with os.fdopen(fd, "w") as stream:
            stream.write(secrets.token_urlsafe(32))


def start():
    secret()
    compose("config", "--quiet")
    compose("up", "--detach", "--build", "--wait", "--wait-timeout", "180", timeout=600)


def stop(destroy=False):
    args = ["down", "--timeout", "15"]
    if destroy:
        args.append("--volumes")
    compose(*args, timeout=90)


def owned_resources():
    verify_context()
    result = {}
    for kind in ["container", "network", "volume"]:
        args = [*DOCKER, kind, "ls"]
        if kind == "container":
            args.append("--all")
        process = subprocess.run(
            [*args, "--filter", f"label=com.docker.compose.project={PROJECT}", "-q"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        result[kind] = process.stdout.split()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "stop", "destroy", "status", "resources"])
    command = parser.parse_args().command
    if command == "start":
        start()
        print(f"Ready at http://127.0.0.1:{PORT}")
    elif command in {"stop", "destroy"}:
        stop(destroy=command == "destroy")
    elif command == "status":
        compose("ps")
    else:
        print(json.dumps(owned_resources(), sort_keys=True))
