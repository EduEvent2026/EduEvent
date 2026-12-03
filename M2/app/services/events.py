from datetime import timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Category, Event
from app.domain.schemas import CategoryCreate, CategoryUpdate, EventCreate, EventResponse


def create_category(db: Session, payload: CategoryCreate) -> Category:
    category = Category(**payload.model_dump())
    db.add(category)
    return save_category(db, category)


def get_category(db: Session, category_id: UUID) -> Category:
    category = db.get(Category, str(category_id))
    if category is None:
        raise HTTPException(404, "Kategoria nie istnieje")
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
            raise HTTPException(409, "Kategoria o tej nazwie już istnieje") from exc
        raise
    db.refresh(category)
    return category


def delete_category(db: Session, category_id: UUID) -> None:
    category = get_category(db, category_id)
    if db.scalar(select(Event.id).where(Event.category_id == category.id).limit(1)) is not None:
        raise HTTPException(409, "Kategoria jest używana przez wydarzenia")
    db.delete(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Kategoria jest używana przez wydarzenia") from exc


def create_event(db: Session, payload: EventCreate, organizer_id: UUID) -> Event:
    category = db.get(Category, str(payload.category_id))
    if category is None:
        raise HTTPException(404, "Kategoria nie istnieje")

    event = Event(
        title=payload.title,
        description=payload.description,
        location=payload.location,
        category=category,
        organizer_id=str(organizer_id),
        start_at=payload.start_at.astimezone(timezone.utc).replace(tzinfo=None),
        end_at=payload.end_at.astimezone(timezone.utc).replace(tzinfo=None),
        capacity=payload.capacity,
        status="DRAFT",
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if db.get(Category, str(payload.category_id)) is None:
            raise HTTPException(404, "Kategoria nie istnieje") from exc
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
    )


def publish_event(db: Session, event_id: UUID, organizer_id: UUID) -> Event:
    return change_status(db, event_id, organizer_id, "DRAFT", "PUBLISHED", "Opublikować można tylko szkic")


def archive_event(db: Session, event_id: UUID, organizer_id: UUID) -> Event:
    return change_status(
        db, event_id, organizer_id, "PUBLISHED", "ARCHIVED",
        "Zarchiwizować można tylko opublikowane wydarzenie",
    )


def change_status(
    db: Session, event_id: UUID, organizer_id: UUID,
    source: str, target: str, conflict_message: str,
) -> Event:
    ownership = (Event.id == str(event_id), Event.organizer_id == str(organizer_id))
    result = db.execute(
        update(Event).where(*ownership, Event.status == source).values(status=target)
    )
    if result.rowcount == 0:
        if db.scalar(select(Event.id).where(*ownership)) is None:
            raise HTTPException(404, "Wydarzenie nie istnieje")
        raise HTTPException(409, conflict_message)
    db.commit()
    return db.get(Event, str(event_id))
