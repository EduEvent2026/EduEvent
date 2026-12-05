from abc import ABC, abstractmethod
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AttendanceRecord, EventProjection


class IAttendanceRepository(ABC):

    @abstractmethod
    def find_by_event_and_user(
        self,
        event_id: UUID,
        user_id: UUID,
    ) -> AttendanceRecord | None:
        raise NotImplementedError

    @abstractmethod
    def find_by_event(
        self,
        event_id: UUID,
    ) -> list[AttendanceRecord]:
        raise NotImplementedError
    
    @abstractmethod
    def find_by_user_with_events(
        self,
        user_id: UUID,
    ) -> list[tuple[AttendanceRecord, EventProjection]]:
        raise NotImplementedError

    @abstractmethod
    def save(
        self,
        record: AttendanceRecord,
    ) -> AttendanceRecord:
        raise NotImplementedError


class SqlAlchemyAttendanceRepository(IAttendanceRepository):

    def __init__(self, db: Session):
        self.db = db

    def find_by_event_and_user(
        self,
        event_id: UUID,
        user_id: UUID,
    ) -> AttendanceRecord | None:

        statement = select(AttendanceRecord).where(
            AttendanceRecord.event_id == str(event_id),
            AttendanceRecord.user_id == str(user_id),
        )

        return self.db.scalar(statement)

    def find_by_event(
        self,
        event_id: UUID,
    ) -> list[AttendanceRecord]:
        statement = (
                select(AttendanceRecord)
                .where(AttendanceRecord.event_id == str(event_id))
                .order_by(AttendanceRecord.marked_at.asc())
            )
        return list(self.db.scalars(statement).all())

    def find_by_user_with_events(
        self,
        user_id: UUID,
    ) -> list[tuple[AttendanceRecord, EventProjection]]:
        statement = (
            select(AttendanceRecord, EventProjection)
            .join(
                EventProjection,
                AttendanceRecord.event_id == EventProjection.id,
            )
            .where(AttendanceRecord.user_id == str(user_id))
            .order_by(EventProjection.starts_at.desc())
        )
        return list(self.db.execute(statement).all())

    def save(
        self,
        record: AttendanceRecord,
    ) -> AttendanceRecord:

        self.db.add(record)
        self.db.flush()

        return record