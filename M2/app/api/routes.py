from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.models import Category, Event
from app.db.session import get_db
from app.domain.schemas import (
    CategoryCreate, CategoryResponse, CategoryUpdate, EventCreate, EventResponse, EventUpdate, Page,
)
from app.errors import ApiError
from app.security.auth import bearer_token, current_user, require_role, require_user
from app.services import events

router = APIRouter()


@router.post("/events", status_code=201, tags=["Wydarzenia"])
def create_event(
    payload: EventCreate, request: Request, response: Response,
    organizer_id: UUID = Depends(require_user), db: Session = Depends(get_db),
) -> EventResponse:
    event = events.create_event(db, payload, organizer_id)
    response.headers["Location"] = str(request.url_for("get_event", event_id=event.id))
    return events.event_response(event)


@router.get("/events", tags=["Wydarzenia"])
def list_events(
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> Page[EventResponse]:
    query = (
        select(Event).where(Event.status == "PUBLISHED")
        .options(joinedload(Event.category)).order_by(Event.start_at, Event.id)
    )
    items, total = events.paginated(db, query, page, size)
    return Page(items=[events.event_response(event) for event in items], total=total, page=page, size=size)


@router.get("/events/{event_id}", tags=["Wydarzenia"])
def get_event(
    event_id: UUID, claims: dict | None = Depends(current_user), db: Session = Depends(get_db),
) -> EventResponse:
    event = db.get(Event, str(event_id))
    owner = claims is not None and event is not None and UUID(claims["sub"]) == UUID(event.organizer_id)
    if event is None or (event.status != "PUBLISHED" and not owner):
        raise ApiError(404, "EVENT_NOT_FOUND", "Wydarzenie nie istnieje")
    return events.event_response(event)


@router.patch("/events/{event_id}", tags=["Wydarzenia"])
def update_event(
    event_id: UUID, payload: EventUpdate, organizer_id: UUID = Depends(require_user),
    token: str = Depends(bearer_token), db: Session = Depends(get_db),
) -> EventResponse:
    return events.event_response(events.update_event(db, event_id, payload, organizer_id, token))


@router.post("/events/{event_id}/publish", tags=["Wydarzenia"])
def publish_event(
    event_id: UUID, organizer_id: UUID = Depends(require_user),
    db: Session = Depends(get_db),
) -> EventResponse:
    return events.event_response(events.publish_event(db, event_id, organizer_id))


@router.post("/events/{event_id}/archive", tags=["Wydarzenia"])
def archive_event(
    event_id: UUID, organizer_id: UUID = Depends(require_user),
    db: Session = Depends(get_db),
) -> EventResponse:
    return events.event_response(events.archive_event(db, event_id, organizer_id))


@router.post("/events/{event_id}/cancel", tags=["Wydarzenia"])
def cancel_event(
    event_id: UUID, organizer_id: UUID = Depends(require_user),
    token: str = Depends(bearer_token), db: Session = Depends(get_db),
) -> EventResponse:
    return events.event_response(events.cancel_event(db, event_id, organizer_id, token))


@router.delete("/events/{event_id}", status_code=204, tags=["Wydarzenia"])
def delete_event(
    event_id: UUID, organizer_id: UUID = Depends(require_user),
    db: Session = Depends(get_db),
) -> Response:
    events.delete_event(db, event_id, organizer_id)
    return Response(status_code=204)


@router.get("/categories", tags=["Kategorie"])
def list_categories(
    page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> Page[CategoryResponse]:
    items, total = events.paginated(db, select(Category).order_by(Category.name, Category.id), page, size)
    return Page(items=[CategoryResponse.model_validate(category) for category in items], total=total, page=page, size=size)


@router.post("/categories", status_code=201, tags=["Kategorie"])
def create_category(
    payload: CategoryCreate, db: Session = Depends(get_db),
    _: UUID = Depends(require_role("admin")),
) -> CategoryResponse:
    return CategoryResponse.model_validate(events.create_category(db, payload))


@router.get("/categories/{category_id}", tags=["Kategorie"])
def get_category(category_id: UUID, db: Session = Depends(get_db)) -> CategoryResponse:
    return CategoryResponse.model_validate(events.get_category(db, category_id))


@router.patch("/categories/{category_id}", tags=["Kategorie"])
def update_category(
    category_id: UUID, payload: CategoryUpdate, db: Session = Depends(get_db),
    _: UUID = Depends(require_role("admin")),
) -> CategoryResponse:
    return CategoryResponse.model_validate(events.update_category(db, category_id, payload))


@router.delete("/categories/{category_id}", status_code=204, tags=["Kategorie"])
def delete_category(
    category_id: UUID, db: Session = Depends(get_db),
    _: UUID = Depends(require_role("admin")),
) -> Response:
    events.delete_category(db, category_id)
    return Response(status_code=204)
