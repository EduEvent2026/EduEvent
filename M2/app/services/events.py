from datetime import datetime
from typing import NoReturn
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Category, Event
from app.domain.schemas import CategoryCreate, CategoryUpdate, EventCreate, EventResponse, EventUpdate
from app.errors import ApiError
from app.integrations.notifications import send_notification

# Zmiana tych pól opublikowanego wydarzenia powoduje powiadomienie uczestników.
NOTIFIED_FIELDS = {"start_at": "startsAt", "end_at": "endsAt", "location": "location"}


def create_category(db: Session, payload: CategoryCreate) -> Category:
    category = Category(**payload.model_dump())
    db.add(category)
    return save_category(db, category)


def get_category(db: Session, category_id: UUID) -> Category:
    category = db.get(Category, str(category_id))
    if category is None:
        raise ApiError(404, "CATEGORY_NOT_FOUND", "Kategoria nie istnieje")
    return category


def update_category(db: Session, category_id: UUID, payload: CategoryUpdate) -> Category:
    category = get_category(db, category_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(category, field, value)
    return save_category(db, category)


def save_category(db: Session, category: Category) -> Category:
    name = category.name
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if db.scalar(select(Category.id).where(Category.name == name)):
            raise ApiError(409, "CATEGORY_NAME_TAKEN", "Kategoria o tej nazwie już istnieje") from exc
        raise
    db.refresh(category)
    return category


def delete_category(db: Session, category_id: UUID) -> None:
    category = get_category(db, category_id)
    if db.scalar(select(Event.id).where(Event.category_id == category.id).limit(1)) is not None:
        raise ApiError(409, "CATEGORY_IN_USE", "Kategoria jest używana przez wydarzenia")
    db.delete(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "CATEGORY_IN_USE", "Kategoria jest używana przez wydarzenia") from exc


def create_event(db: Session, payload: EventCreate, organizer_id: UUID) -> Event:
    category = db.get(Category, str(payload.category_id))
    if category is None:
        raise ApiError(404, "CATEGORY_NOT_FOUND", "Kategoria nie istnieje")

    event = Event(
        title=payload.title,
        description=payload.description,
        location=payload.location,
        category=category,
        organizer_id=str(organizer_id),
        start_at=payload.start_at.replace(tzinfo=None),
        end_at=payload.end_at.replace(tzinfo=None),
        capacity=payload.capacity,
        status="DRAFT",
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if db.get(Category, str(payload.category_id)) is None:
            raise ApiError(404, "CATEGORY_NOT_FOUND", "Kategoria nie istnieje") from exc
        raise
    db.refresh(event)
    return event


def paginated(db: Session, query, page: int, size: int):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    return db.scalars(query.offset((page - 1) * size).limit(size)).all(), total


def event_response(event: Event) -> EventResponse:
    return EventResponse(
        id=event.id, organizer_id=event.organizer_id, category_id=event.category_id,
        category_name=event.category.name, title=event.title, description=event.description,
        location=event.location, start_at=event.start_at, end_at=event.end_at,
        capacity=event.capacity, status=event.status,
        created_at=event.created_at, updated_at=event.updated_at,
    )


def publish_event(db: Session, event_id: UUID, organizer_id: UUID) -> Event:
    return change_status(db, event_id, organizer_id, "DRAFT", "PUBLISHED", "Opublikować można tylko szkic")


def archive_event(db: Session, event_id: UUID, organizer_id: UUID) -> Event:
    return change_status(
        db, event_id, organizer_id, "PUBLISHED", "ARCHIVED",
        "Zarchiwizować można tylko opublikowane wydarzenie",
    )


def cancel_event(db: Session, event_id: UUID, organizer_id: UUID, token: str) -> Event:
    event = change_status(
        db, event_id, organizer_id, "PUBLISHED", "CANCELLED",
        "Odwołać można tylko opublikowane wydarzenie",
    )
    send_notification(token, "EVENT_CANCELLED", event.id, event.title)
    return event


def delete_event(db: Session, event_id: UUID, organizer_id: UUID) -> None:
    ownership = owned_by(event_id, organizer_id)
    result = db.execute(delete(Event).where(*ownership, Event.status == "DRAFT"))
    if result.rowcount == 0:
        raise_not_changed(db, ownership, "Usunąć można tylko szkic")
    db.commit()


def update_event(
    db: Session, event_id: UUID, payload: EventUpdate, organizer_id: UUID, token: str,
) -> Event:
    # Blokada rekordu: równoległa archiwizacja lub odwołanie czeka na koniec edycji.
    event = db.scalar(select(Event).where(*owned_by(event_id, organizer_id)).with_for_update())
    if event is None:
        raise ApiError(404, "EVENT_NOT_FOUND", "Wydarzenie nie istnieje")
    if event.status not in ("DRAFT", "PUBLISHED"):
        raise ApiError(409, "INVALID_EVENT_STATUS", "Edytować można tylko szkic lub opublikowane wydarzenie")

    values = payload.model_dump(exclude_unset=True)
    for field in ("start_at", "end_at"):
        if field in values:
            values[field] = values[field].replace(tzinfo=None)
    if "category_id" in values:
        values["category_id"] = get_category(db, values["category_id"]).id

    if values.get("end_at", event.end_at) <= values.get("start_at", event.start_at):
        raise ApiError(400, "VALIDATION_ERROR", "endsAt musi być późniejsze niż startsAt")
    # Wariant przejściowy do uzgodnienia z M4, który zna liczbę zajętych miejsc.
    if event.status == "PUBLISHED" and values.get("capacity", event.capacity) < event.capacity:
        raise ApiError(409, "CAPACITY_REDUCTION_NOT_ALLOWED", "Nie można obniżyć limitu miejsc opublikowanego wydarzenia")

    changed = []
    if event.status == "PUBLISHED":
        changed = [
            {"field": name, "oldValue": contract_value(getattr(event, field)), "newValue": contract_value(values[field])}
            for field, name in NOTIFIED_FIELDS.items()
            if field in values and values[field] != getattr(event, field)
        ]

    for field, value in values.items():
        setattr(event, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "category_id" in values and db.get(Category, values["category_id"]) is None:
            raise ApiError(404, "CATEGORY_NOT_FOUND", "Kategoria nie istnieje") from exc
        raise

    if changed:
        send_notification(token, "EVENT_CHANGED", event.id, event.title, changed)
    return event


def contract_value(value: datetime | str) -> str:
    return f"{value.isoformat()}Z" if isinstance(value, datetime) else value


def owned_by(event_id: UUID, organizer_id: UUID) -> tuple:
    return Event.id == str(event_id), Event.organizer_id == str(organizer_id)


def raise_not_changed(db: Session, ownership: tuple, conflict_message: str) -> NoReturn:
    if db.scalar(select(Event.id).where(*ownership)) is None:
        raise ApiError(404, "EVENT_NOT_FOUND", "Wydarzenie nie istnieje")
    raise ApiError(409, "INVALID_EVENT_STATUS", conflict_message)


def change_status(
    db: Session, event_id: UUID, organizer_id: UUID,
    source: str, target: str, conflict_message: str,
) -> Event:
    ownership = owned_by(event_id, organizer_id)
    result = db.execute(
        update(Event).where(*ownership, Event.status == source).values(status=target)
    )
    if result.rowcount == 0:
        raise_not_changed(db, ownership, conflict_message)
    db.commit()
    return db.get(Event, str(event_id))
