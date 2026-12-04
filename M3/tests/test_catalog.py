from datetime import datetime, timezone
from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from app.api.exceptions import CatalogAPIException
from app.api.router import get_catalog_service
from app.domain.models import Category, EventDetails, EventStatus
from app.main import app
from app.services.catalog_service import CatalogService


CAT_AI = UUID("11111111-1111-1111-1111-111111111111")
CAT_SEC = UUID("22222222-2222-2222-2222-222222222222")
EVENT_PUB_1 = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
EVENT_PUB_2 = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
EVENT_DRAFT = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")


SAMPLE_EVENTS = [
    EventDetails(
        id=EVENT_PUB_1,
        categoryId=CAT_AI,
        categoryName="AI",
        organizerId=uuid4(),
        title="Python Workshop",
        description="FastAPI deep dive",
        location="Lodz",
        startsAt=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        endsAt=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc),
        capacity=50,
        status=EventStatus.PUBLISHED,
    ),
    EventDetails(
        id=EVENT_PUB_2,
        categoryId=CAT_SEC,
        categoryName="Security",
        organizerId=uuid4(),
        title="Cybersecurity Summit",
        description="Network defense",
        location="Warszawa",
        startsAt=datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc),
        endsAt=datetime(2026, 12, 15, 17, 0, tzinfo=timezone.utc),
        capacity=100,
        status=EventStatus.PUBLISHED,
    ),
    EventDetails(
        id=EVENT_DRAFT,
        categoryId=CAT_AI,
        categoryName="AI",
        organizerId=uuid4(),
        title="Hidden Draft",
        description="Not published",
        location="Lodz",
        startsAt=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
        endsAt=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
        capacity=20,
        status=EventStatus.DRAFT,
    ),
]


class FakeModule2Client:
    def __init__(self, fail: bool = False) -> None:
        self._fail = fail

    async def get_events(self, page: int = 1, size: int = 100):
        if self._fail:
            raise CatalogAPIException(503, "MODULE2_UNAVAILABLE", "Module 2 unavailable")
        return SAMPLE_EVENTS, len(SAMPLE_EVENTS)

    async def get_event(self, event_id: UUID):
        if self._fail:
            raise CatalogAPIException(503, "MODULE2_UNAVAILABLE", "Module 2 unavailable")
        for event in SAMPLE_EVENTS:
            if event.id == event_id:
                return event
        return None

    async def get_categories(self, page: int = 1, size: int = 20):
        return [Category(id=CAT_AI, name="AI", description="AI talks")], 1


def _client(fail: bool = False) -> TestClient:
    app.dependency_overrides[get_catalog_service] = lambda: CatalogService(FakeModule2Client(fail=fail))
    return TestClient(app)


def test_list_catalog_events_filters_published_and_sorts():
    client = _client()
    res = client.get("/api/v1/catalog/events?sortBy=title&sortOrder=asc")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert [item["title"] for item in data["items"]] == ["Cybersecurity Summit", "Python Workshop"]


def test_list_catalog_events_query_and_category_filter():
    client = _client()
    res = client.get(f"/api/v1/catalog/events?query=python&categoryId={CAT_AI}")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == str(EVENT_PUB_1)


def test_list_catalog_events_invalid_dates_returns_400():
    client = _client()
    res = client.get("/api/v1/catalog/events?dateFrom=2026-12-20T00:00:00Z&dateTo=2026-12-10T00:00:00Z")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_QUERY_PARAMS"


def test_get_event_details_published_returns_200():
    client = _client()
    res = client.get(f"/api/v1/catalog/events/{EVENT_PUB_1}")
    assert res.status_code == 200
    assert res.json()["title"] == "Python Workshop"


def test_get_event_details_draft_returns_404():
    client = _client()
    res = client.get(f"/api/v1/catalog/events/{EVENT_DRAFT}")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "EVENT_NOT_FOUND"


def test_get_event_details_invalid_uuid_returns_400():
    client = _client()
    res = client.get("/api/v1/catalog/events/not-a-uuid")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_QUERY_PARAMS"


def test_module2_unavailable_returns_503():
    client = _client(fail=True)
    res = client.get("/api/v1/catalog/events")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "MODULE2_UNAVAILABLE"
