from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AttendanceRecord
from app.repositories import IAttendanceRepository
from app.schemas import AttendanceMarkRequest


class AttendanceService:

    def __init__(
        self,
        db: Session,
        repository: IAttendanceRepository,
    ):
        self.db = db
        self.repository = repository

    def mark_attendance(
        self,
        payload: AttendanceMarkRequest,
    ) -> AttendanceRecord:

        record = self.repository.find_by_event_and_user(
            payload.event_id,
            payload.user_id,
        )

        try:
            now = datetime.now(timezone.utc)

            if record is None:
                record = AttendanceRecord(
                    event_id=str(payload.event_id),
                    user_id=str(payload.user_id),
                    status=payload.status,
                    marked_by_user_id=str(payload.marked_by_user_id),
                    marked_at=now,
                )
            else:
                record.status = payload.status
                record.marked_by_user_id = str(
                    payload.marked_by_user_id
                )
                record.marked_at = now

            self.repository.save(record)

            self.db.commit()
            self.db.refresh(record)

            return record

        except Exception:
            self.db.rollback()
            raise

    def get_event_attendance(
        self,
        event_id: UUID,
    ) -> list[AttendanceRecord]:

        return self.repository.find_by_event(event_id)