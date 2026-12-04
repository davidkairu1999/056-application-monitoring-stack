"""Safety contracts; these mocks are not evidence of a running Docker stack."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


def load_stack():
    spec = importlib.util.spec_from_file_location(
        "stack_under_test", Path(__file__).resolve().parents[1] / "scripts" / "stack.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", ["other-project", "p100-056-../private", "p100-056-"])
def test_invalid_project_name_rejected(monkeypatch, name):
    monkeypatch.setenv("P100_PROJECT", name)
    with pytest.raises(SystemExit, match="P100_PROJECT"):
        load_stack()


def test_remote_docker_context_rejected(monkeypatch):
    stack = load_stack()
    run = MagicMock(return_value=SimpleNamespace(stdout="ssh://remote.example\n"))
    monkeypatch.setattr(stack.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="nonlocal Docker context"):
        stack.compose("up")
    assert run.call_count == 1


def test_context_explicit_and_stopped_containers_included(monkeypatch):
    monkeypatch.setenv("P100_DOCKER_CONTEXT", "default")
    stack = load_stack()
    run = MagicMock(
        side_effect=[
            SimpleNamespace(stdout="unix:///var/run/docker.sock\n"),
            SimpleNamespace(stdout="stopped-container\n"),
            SimpleNamespace(stdout="network\n"),
            SimpleNamespace(stdout="volume\n"),
        ]
    )
    monkeypatch.setattr(stack.subprocess, "run", run)
    assert stack.owned_resources() == {
        "container": ["stopped-container"],
        "network": ["network"],
        "volume": ["volume"],
    }
    commands = [call.args[0] for call in run.call_args_list]
    assert all(command[:3] == ["docker", "--context", "default"] for command in commands)
    assert "--all" in commands[1]
    assert all(f"label=com.docker.compose.project={stack.PROJECT}" in c for c in commands[1:])


def test_generated_secret_is_private_on_host_and_readable_in_container(tmp_path, monkeypatch):
    stack = load_stack()
    monkeypatch.setattr(stack, "ROOT", tmp_path)
    stack.secret()
    scratch = tmp_path / ".scratch"
    target = scratch / "grafana-admin-password"
    assert scratch.stat().st_mode & 0o777 == 0o700
    assert target.stat().st_mode & 0o777 == 0o444
    original = target.read_bytes()
    assert len(original) >= 40
    stack.secret()
    assert target.read_bytes() == original


def test_secret_symlink_rejected(tmp_path, monkeypatch):
    stack = load_stack()
    monkeypatch.setattr(stack, "ROOT", tmp_path)
    directory = tmp_path / ".scratch"
    directory.mkdir(mode=0o700)
    target = tmp_path / "unrelated"
    target.write_text("unchanged")
    (directory / "grafana-admin-password").symlink_to(target)
    with pytest.raises(RuntimeError, match="symlink"):
        stack.secret()
    assert target.read_text() == "unchanged"
