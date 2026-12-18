import hashlib
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db
from app.models import (
    ChatSession,
    Message,
    RateLimitEvent,
    UsageRecord,
)


TEST_API_KEY = "test-api-key"


@pytest.fixture
def test_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(test_db, monkeypatch):
    monkeypatch.setenv("API_KEY", TEST_API_KEY)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")

    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def headers():
    return {"X-API-Key": TEST_API_KEY}


def create_test_session(client, headers):
    response = client.post("/sessions", headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


# -----------------------------------------------
# AUTHENTICATION TESTS
# -----------------------------------------------

def test_valid_api_key(client, headers):
    response = client.get("/", headers=headers)

    assert response.status_code == 200
    assert "running" in response.json()["message"]


def test_invalid_api_key(client):
    response = client.get(
        "/",
        headers={"X-API-Key": "wrong-key"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key"


def test_missing_api_key(client):
    response = client.get("/")

    assert response.status_code == 401


# -----------------------------------------------
# SESSION TESTS
# -----------------------------------------------

def test_create_session(client, headers):
    response = client.post("/sessions", headers=headers)

    assert response.status_code == 201
    assert "id" in response.json()


def test_session_isolation(client, headers):
    session_one = create_test_session(client, headers)
    session_two = create_test_session(client, headers)

    client.post(
        f"/sessions/{session_one}/messages",
        headers=headers,
        json={
            "role": "user",
            "content": "Message for session one",
            "tokens": 5,
        },
    )

    client.post(
        f"/sessions/{session_two}/messages",
        headers=headers,
        json={
            "role": "user",
            "content": "Message for session two",
            "tokens": 6,
        },
    )

    first_history = client.get(
        f"/sessions/{session_one}/messages",
        headers=headers,
    ).json()

    second_history = client.get(
        f"/sessions/{session_two}/messages",
        headers=headers,
    ).json()

    assert len(first_history["messages"]) == 1
    assert len(second_history["messages"]) == 1

    assert (
        first_history["messages"][0]["content"]
        == "Message for session one"
    )

    assert (
        second_history["messages"][0]["content"]
        == "Message for session two"
    )


def test_session_not_found(client, headers):
    response = client.get(
        "/sessions/99999/messages",
        headers=headers,
    )

    assert response.status_code == 404


def test_delete_session(client, headers):
    session_id = create_test_session(client, headers)

    response = client.delete(
        f"/sessions/{session_id}",
        headers=headers,
    )

    assert response.status_code == 200

    history = client.get(
        f"/sessions/{session_id}/messages",
        headers=headers,
    )

    assert history.status_code == 404


# -----------------------------------------------
# RATE LIMIT TEST
# -----------------------------------------------

def test_rate_limit_returns_429(client, headers, test_db):
    session_id = create_test_session(client, headers)

    key_hash = hashlib.sha256(
        TEST_API_KEY.encode()
    ).hexdigest()

    now = datetime.now(timezone.utc)

    test_db.add_all([
        RateLimitEvent(
            api_key_hash=key_hash,
            created_at=now - timedelta(minutes=10),
        )
        for _ in range(20)
    ])

    test_db.commit()

    response = client.post(
        f"/sessions/{session_id}/chat",
        headers=headers,
        json={
            "role": "user",
            "content": "This should be rate limited",
            "tokens": 5,
        },
    )

    assert response.status_code == 429
    assert response.json() == {
        "detail": "Rate limit exceeded"
    }
    assert "Retry-After" in response.headers


# -----------------------------------------------
# MOCKED STREAMING TEST
# -----------------------------------------------

def test_mocked_streaming_and_usage(
    client,
    headers,
    test_db,
    monkeypatch,
):
    from app.streaming import genai

    session_id = create_test_session(client, headers)

    class FakeClient:
        def __init__(self, api_key):
            self.api_key = api_key

    monkeypatch.setattr(
        genai,
        "Client",
        FakeClient,
    )

    fake_chunks = [
        SimpleNamespace(
            text="Hello ",
            usage_metadata=None,
        ),
        SimpleNamespace(
            text="from mocked Gemini!",
            usage_metadata=SimpleNamespace(
                prompt_token_count=10,
                candidates_token_count=8,
                total_token_count=18,
            ),
        ),
    ]

    monkeypatch.setattr(
        "app.streaming.start_gemini_stream",
        lambda client, model_name, contents: iter(fake_chunks),
    )

    response = client.post(
        f"/sessions/{session_id}/chat",
        headers=headers,
        json={
            "role": "user",
            "content": "Say hello",
            "tokens": 3,
        },
    )

    assert response.status_code == 200
    assert response.text == "Hello from mocked Gemini!"

    messages = test_db.query(Message).filter(
        Message.session_id == session_id
    ).all()

    assistant_messages = [
        message for message in messages
        if message.role == "assistant"
    ]

    assert len(assistant_messages) == 1
    assert assistant_messages[0].content == (
        "Hello from mocked Gemini!"
    )

    usage = test_db.query(UsageRecord).filter(
        UsageRecord.session_id == session_id
    ).one()

    assert usage.prompt_tokens == 10
    assert usage.completion_tokens == 8
    assert usage.total_tokens == 18
    assert usage.cost_usd > 0


# -----------------------------------------------
# BONUS USAGE ENDPOINT TEST
# -----------------------------------------------

def test_usage_endpoint(client, headers, test_db):
    session_id = create_test_session(client, headers)

    key_hash = hashlib.sha256(
        TEST_API_KEY.encode()
    ).hexdigest()

    test_db.add(
        UsageRecord(
            session_id=session_id,
            api_key_hash=key_hash,
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            cost_usd=0.001,
        )
    )

    test_db.commit()

    response = client.get(
        "/usage",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_requests"] == 1
    assert data["total_prompt_tokens"] == 10
    assert data["total_completion_tokens"] == 5
    assert data["total_tokens"] == 15
    assert data["total_cost_usd"] == 0.001