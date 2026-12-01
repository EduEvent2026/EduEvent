from abc import ABC, abstractmethod
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AttendanceRecord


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

        statement = select(AttendanceRecord).where(
            AttendanceRecord.event_id == str(event_id)
        )

        return list(self.db.scalars(statement).all())

    def save(
        self,
        record: AttendanceRecord,
    ) -> AttendanceRecord:

        self.db.add(record)
        self.db.flush()

        return record