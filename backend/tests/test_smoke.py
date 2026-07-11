"""End-to-end smoke tests — run with the mock model (no API key needed):

    cd backend && python -m pytest tests/ -v
"""

from fastapi.testclient import TestClient

from app.main import app
from app.rag.seed_data import seed
from app.rag.store import store

if not store.categories():
    seed(store)

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert set(body["rag_categories"]) == {"crm", "jira", "repositories"}


def test_patterns_listed():
    r = client.get("/api/patterns")
    ids = {p["id"] for p in r.json()["patterns"]}
    assert ids == {"react", "supervisor", "reflection"}


def test_rag_search_scoped_by_category():
    hits = store.search("checkout latency", category="jira")
    assert hits and hits[0].document.source == "jira:PROJ-142"
    assert all(h.document.category == "jira" for h in hits)


def test_react_chat_uses_tools():
    r = client.post(
        "/api/chat",
        json={
            "message": "What is 21 * 2 and which jira ticket covers flaky tests?",
            "thread_id": "t-react",
            "pattern": "react",
        },
    )
    assert r.status_code == 200
    body = r.json()
    tool_msgs = [m for m in body["messages"] if m["type"] == "tool"]
    assert any("21 * 2 = 42" in m["content"] for m in tool_msgs)
    assert any("PROJ-160" in m["content"] for m in tool_msgs)


def test_supervisor_delegates_a2a():
    r = client.post(
        "/api/chat",
        json={
            "message": "Which customer renewal is at risk?",
            "thread_id": "t-super",
            "pattern": "supervisor",
        },
    )
    assert r.status_code == 200
    body = r.json()
    ai_msgs = [m for m in body["messages"] if m["type"] == "ai"]
    assert any(
        tc["name"].startswith("transfer_to_") for m in ai_msgs for tc in m["tool_calls"]
    )
    assert "acme" in body["answer"].lower()


def test_reflection_iterates():
    r = client.post(
        "/api/chat",
        json={
            "message": "Plan how to fix our churn problem using crm notes",
            "thread_id": "t-reflect",
            "pattern": "reflection",
        },
    )
    assert r.status_code == 200
    body = r.json()
    critic_msgs = [m for m in body["messages"] if m["type"] == "critic"]
    assert len(critic_msgs) >= 2  # one REVISE round + final APPROVED
    assert critic_msgs[-1]["content"].startswith("APPROVED")


def test_continuous_thread_persists():
    client.post(
        "/api/chat",
        json={"message": "what is 2 + 2?", "thread_id": "t-multi", "pattern": "react"},
    )
    r2 = client.post(
        "/api/chat",
        json={"message": "and 3 + 3?", "thread_id": "t-multi", "pattern": "react"},
    )
    history = r2.json()["messages"]
    humans = [m for m in history if m["type"] == "human"]
    assert len(humans) == 2  # both turns live in the same thread


def test_websocket_streaming_protocol():
    with client.websocket_connect("/ws/chat") as ws:
        ws.send_json(
            {
                "type": "chat",
                "thread_id": "t-ws",
                "pattern": "react",
                "message": "search jira for flaky tests",
            }
        )
        types = []
        while True:
            frame = ws.receive_json()
            types.append(frame["type"])
            if frame["type"] == "done":
                assert frame["messages"], "done frame carries thread history"
                break
        assert types[0] == "accepted"
        assert "tool_start" in types and "tool_end" in types
        assert "ai_message" in types
