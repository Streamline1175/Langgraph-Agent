"""Tests for the GitHub Copilot CLI specialist.

The real CLI is not required: a stub executable stands in for `copilot` so
the invocation path, argument passing and A2A handoff are all exercised
hermetically.
"""

import os
import stat

import pytest

from app.config import get_settings
from app.tools.copilot import copilot_available, run_copilot

STUB = """#!/bin/sh
# echo back so tests can assert on prompt + flags
echo "stub-copilot: $@"
"""


@pytest.fixture
def stub_copilot(tmp_path):
    """Point COPILOT_CLI_PATH at a fake copilot binary for one test."""
    exe = tmp_path / "copilot"
    exe.write_text(STUB)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    old = os.environ.get("COPILOT_CLI_PATH")
    os.environ["COPILOT_CLI_PATH"] = str(exe)
    get_settings.cache_clear()
    yield exe
    if old is None:
        os.environ.pop("COPILOT_CLI_PATH", None)
    else:
        os.environ["COPILOT_CLI_PATH"] = old
    get_settings.cache_clear()


@pytest.fixture
def missing_copilot():
    old = os.environ.get("COPILOT_CLI_PATH")
    os.environ["COPILOT_CLI_PATH"] = "copilot-binary-that-does-not-exist"
    get_settings.cache_clear()
    yield
    if old is None:
        os.environ.pop("COPILOT_CLI_PATH", None)
    else:
        os.environ["COPILOT_CLI_PATH"] = old
    get_settings.cache_clear()


def test_run_copilot_invokes_cli(stub_copilot):
    assert copilot_available()
    out = run_copilot("explain the payments service")
    assert out.startswith("stub-copilot:")
    assert "-p explain the payments service" in out
    assert "--allow-all-tools" in out


def test_run_copilot_degrades_when_missing(missing_copilot):
    assert not copilot_available()
    out = run_copilot("anything")
    assert "not installed" in out
    assert "npm install -g @github/copilot" in out


def test_supervisor_hands_off_code_tasks_to_copilot(stub_copilot):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.rag.seed_data import seed
    from app.rag.store import store

    if not store.categories():
        seed(store)

    client = TestClient(app)
    r = client.post(
        "/api/chat",
        json={
            "message": "implement a batch lookup in the TaxEngine module",
            "thread_id": "t-copilot",
            "pattern": "supervisor",
        },
    )
    assert r.status_code == 200
    body = r.json()
    ai_msgs = [m for m in body["messages"] if m["type"] == "ai"]
    assert any(
        tc["name"] == "transfer_to_copilot" for m in ai_msgs for tc in m["tool_calls"]
    )
    # The stub's output made it back through the A2A handoff into the answer.
    assert "stub-copilot" in body["answer"]
