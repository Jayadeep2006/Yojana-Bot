import uuid

from fastapi.testclient import TestClient

from app.api import app


client = TestClient(app)


def test_web_home() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "YojanaBot Web Chat" in response.text


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_chat_intake() -> None:
    payload = {
        "session_id": "test-session-1",
        "user_message": "I am a widow farmer with BPL card",
        "channel": "streamlit",
    }
    response = client.post("/chat", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == "test-session-1"
    assert body["bot_message"]


def test_income_response_progresses_flow() -> None:
    session_id = f"test-session-income-progress-{uuid.uuid4().hex[:8]}"

    r1 = client.post(
        "/chat",
        json={
            "session_id": session_id,
            "user_message": "student",
            "channel": "web",
        },
    )
    assert r1.status_code == 200
    assert "income" in r1.json()["bot_message"].lower()

    r2 = client.post(
        "/chat",
        json={
            "session_id": session_id,
            "user_message": "10000 rupees",
            "channel": "web",
        },
    )
    assert r2.status_code == 200
    msg2 = r2.json()["bot_message"].lower()
    assert "income" not in msg2
