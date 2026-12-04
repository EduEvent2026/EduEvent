import logging
from uuid import uuid4

import httpx
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.models import Base
from app.db.session import get_db
from app.main import app
from app.security.auth import bearer, current_user

OWNER, OTHER, ADMIN = (str(uuid4()) for _ in range(3))


def auth(user: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {user}"}


def fake_current_user(credentials=Depends(bearer)):
    """W testach tokenem jest po prostu UUID użytkownika."""
    if credentials is None:
        return None
    user = credentials.credentials
    return {"sub": user, "realm_access": {"roles": ["admin" if user == ADMIN else "user"]}}


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides = {get_db: test_db, current_user: fake_current_user}
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides = {}


@pytest.fixture
def sent(monkeypatch):
    """Przechwytuje żądania wysyłane do M7."""
    requests = []

    def post(url, **kwargs):
        requests.append({"url": url, **kwargs})
        return httpx.Response(201, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    return requests


@pytest.fixture
def category(client):
    return client.post("/api/v1/categories", json={"name": "Wykład"}, headers=auth(ADMIN)).json()["id"]


@pytest.fixture
def draft(client, category, sent):
    response = client.post("/api/v1/events", headers=auth(OWNER), json={
        "categoryId": category, "title": "Wykład z IO", "description": "Opis", "location": "Aula A1",
        "startsAt": "2026-11-15T10:00:00Z", "endsAt": "2026-11-15T12:00:00Z", "capacity": 30,
    })
    assert response.status_code == 201, response.text
    return f"/api/v1/events/{response.json()['id']}"


@pytest.fixture
def published(client, draft):
    assert client.post(f"{draft}/publish", headers=auth(OWNER)).status_code == 200
    return draft


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert list(response.json()) == ["error"]
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


def test_edit_changes_only_given_fields(client, draft, sent):
    before = client.get(draft, headers=auth(OWNER)).json()
    response = client.patch(draft, json={"description": "Nowy opis"}, headers=auth(OWNER))
    assert response.status_code == 200
    after = response.json()
    assert after.pop("updatedAt") >= before.pop("updatedAt")
    assert after == {**before, "description": "Nowy opis"}
    assert sent == []


@pytest.mark.parametrize("body", [
    {"endsAt": "2026-11-15T09:00:00Z"},
    {"endsAt": "2026-11-15T10:00:00.900Z"},
    {"startsAt": "2026-11-15T13:00:00"},
    {"title": None},
    {"title": "  "},
    {"capacity": 0},
    {"status": "PUBLISHED"},
    {"organizerId": OTHER},
])
def test_invalid_edit_is_rejected(client, draft, body):
    before = client.get(draft, headers=auth(OWNER)).json()
    assert_error(client.patch(draft, json=body, headers=auth(OWNER)), 400, "VALIDATION_ERROR")
    assert client.get(draft, headers=auth(OWNER)).json() == before


def test_edit_category(client, draft):
    missing = client.patch(draft, json={"categoryId": str(uuid4())}, headers=auth(OWNER))
    assert_error(missing, 404, "CATEGORY_NOT_FOUND")
    other = client.post("/api/v1/categories", json={"name": "Warsztat"}, headers=auth(ADMIN)).json()["id"]
    response = client.patch(draft, json={"categoryId": other}, headers=auth(OWNER))
    assert response.json()["categoryName"] == "Warsztat"


def test_only_owner_can_modify(client, published):
    for user, status, code in ((OTHER, 404, "EVENT_NOT_FOUND"), (ADMIN, 404, "EVENT_NOT_FOUND")):
        assert_error(client.patch(published, json={"title": "X"}, headers=auth(user)), status, code)
        assert_error(client.delete(published, headers=auth(user)), status, code)
        assert_error(client.post(f"{published}/cancel", headers=auth(user)), status, code)
    response = client.patch(published, json={"title": "X"})
    assert_error(response, 401, "UNAUTHORIZED")
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_delete_draft(client, draft):
    response = client.delete(draft, headers=auth(OWNER))
    assert (response.status_code, response.content) == (204, b"")
    assert_error(client.get(draft, headers=auth(OWNER)), 404, "EVENT_NOT_FOUND")


def test_published_event_cannot_be_deleted(client, published):
    assert_error(client.delete(published, headers=auth(OWNER)), 409, "INVALID_EVENT_STATUS")
    assert client.get(published).status_code == 200


def test_published_capacity_can_only_grow(client, published, sent):
    assert_error(
        client.patch(published, json={"capacity": 29}, headers=auth(OWNER)), 409, "CAPACITY_REDUCTION_NOT_ALLOWED",
    )
    assert client.patch(published, json={"capacity": 40}, headers=auth(OWNER)).json()["capacity"] == 40
    assert sent == []


def test_changed_date_notifies_m7(client, published, sent, monkeypatch):
    monkeypatch.setenv("NOTIFICATIONS_API_URL", "http://m7:8007/")
    body = {"startsAt": "2026-11-15T12:00:00+01:00", "endsAt": "2026-11-15T13:00:00+01:00", "title": "Nowy tytuł"}
    assert client.patch(published, json=body, headers=auth(OWNER)).status_code == 200
    assert len(sent) == 1
    assert sent[0]["url"] == "http://m7:8007/notifications"
    assert sent[0]["headers"] == auth(OWNER)
    # endsAt to ten sam moment zapisany z innym offsetem, więc nie jest zmianą.
    assert sent[0]["json"] == {
        "type": "EVENT_CHANGED", "eventId": published.rsplit("/", 1)[1], "eventTitle": "Nowy tytuł",
        "changed": [{"field": "startsAt", "oldValue": "2026-11-15T10:00:00Z", "newValue": "2026-11-15T11:00:00Z"}],
    }


def test_cancel_notifies_once(client, published, sent):
    response = client.post(f"{published}/cancel", headers=auth(OWNER))
    assert (response.status_code, response.json()["status"]) == (200, "CANCELLED")
    assert_error(client.post(f"{published}/cancel", headers=auth(OWNER)), 409, "INVALID_EVENT_STATUS")
    assert_error(client.patch(published, json={"title": "X"}, headers=auth(OWNER)), 409, "INVALID_EVENT_STATUS")
    assert [request["json"] for request in sent] == [
        {"type": "EVENT_CANCELLED", "eventId": published.rsplit("/", 1)[1], "eventTitle": "Wykład z IO"},
    ]
    assert client.get("/api/v1/events").json()["total"] == 0
    assert client.get(published).status_code == 404
    assert client.get(published, headers=auth(OWNER)).status_code == 200


def test_draft_cannot_be_cancelled(client, draft, sent):
    assert_error(client.post(f"{draft}/cancel", headers=auth(OWNER)), 409, "INVALID_EVENT_STATUS")
    assert sent == []


def test_m7_failure_does_not_undo_change(client, published, monkeypatch, caplog):
    def post(url, **kwargs):
        raise httpx.ConnectError("brak połączenia")

    monkeypatch.setattr(httpx, "post", post)
    with caplog.at_level(logging.WARNING):
        response = client.patch(published, json={"location": "Sala 204"}, headers=auth(OWNER))
    assert response.status_code == 200
    assert client.get(published).json()["location"] == "Sala 204"
    assert "EVENT_CHANGED" in caplog.text and published.rsplit("/", 1)[1] in caplog.text
    assert OWNER not in caplog.text


def test_public_list_contains_only_published(client, draft):
    assert client.get("/api/v1/events").json()["total"] == 0
    client.post(f"{draft}/publish", headers=auth(OWNER))
    page = client.get("/api/v1/events").json()
    assert page["total"] == 1
    assert {"createdAt", "updatedAt"} <= page["items"][0].keys()


def test_framework_errors_share_format(client):
    assert_error(client.get("/nie-ma"), 404, "HTTP_404")
    assert_error(client.get("/api/v1/events/nie-uuid"), 400, "VALIDATION_ERROR")
