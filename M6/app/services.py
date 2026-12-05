from datetime import datetime, timezone
from uuid import UUID
from typing import Mapping

from sqlalchemy.orm import Session

from app.clients import IEventsAPI, IRegistrationsAPI
from app.exceptions import participant_not_registered_error
from app.models import AttendanceRecord, EventProjection
from app.repositories import IAttendanceRepository
from app.schemas import (
    AttendanceHistoryResponse,
    AttendanceMarkRequest,
    AttendanceStatisticsResponse,
    ParticipantAttendanceResponse,
)


class AttendanceService:
    def __init__(
        self,
        db: Session,
        repository: IAttendanceRepository,
        events_api: IEventsAPI,
        registrations_api: IRegistrationsAPI,
    ):
        self.db = db
        self.repository = repository
        self.events_api = events_api
        self.registrations_api = registrations_api

    async def _ensure_event_projection(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None,
    ) -> None:
        projection = self.db.get(EventProjection, str(event_id))
        if projection is not None:
            return

        event = await self.events_api.get_event_details(
            event_id=event_id,
            auth_headers=auth_headers,
        )
        projection = EventProjection(
            id=str(event.id),
            title=event.title,
            starts_at=event.starts_at,
            source_updated_at=event.source_updated_at,
        )

        try:
            self.db.add(projection)
            self.db.flush()
        except Exception:
            self.db.rollback()
            if self.db.get(EventProjection, str(event_id)) is None:
                raise

    async def mark_attendance(
        self,
        payload: AttendanceMarkRequest,
        marked_by_user_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> AttendanceRecord:
        is_registered = await self.registrations_api.is_user_registered(
            event_id=payload.event_id,
            user_id=payload.user_id,
            auth_headers=auth_headers,
        )
        if not is_registered:
            raise participant_not_registered_error()

        await self._ensure_event_projection(
            event_id=payload.event_id,
            auth_headers=auth_headers,
        )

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
                    marked_by_user_id=str(marked_by_user_id),
                    marked_at=now,
                )
            else:
                record.status = payload.status
                record.marked_by_user_id = str(marked_by_user_id)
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

    async def get_event_participants(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> list[ParticipantAttendanceResponse]:
        registrations = await self.registrations_api.get_event_registrations(
            event_id=event_id,
            auth_headers=auth_headers,
        )
        attendance_records = self.repository.find_by_event(event_id)
        attendance_by_user = {
            record.user_id: record for record in attendance_records
        }

        return [
            ParticipantAttendanceResponse(
                registration_id=registration.id,
                user_id=registration.user_id,
                registration_status=registration.status,
                attendance_status=(
                    attendance_by_user[str(registration.user_id)].status
                    if str(registration.user_id) in attendance_by_user
                    else None
                ),
                marked_at=(
                    attendance_by_user[str(registration.user_id)].marked_at
                    if str(registration.user_id) in attendance_by_user
                    else None
                ),
            )
            for registration in registrations
        ]

    def get_user_history(
        self,
        user_id: UUID,
    ) -> list[AttendanceHistoryResponse]:
        rows = self.repository.find_by_user_with_events(user_id)
        return [
            AttendanceHistoryResponse(
                event_id=UUID(event.id),
                event_title=event.title,
                event_starts_at=event.starts_at,
                attendance_status=record.status,
                marked_at=record.marked_at,
            )
            for record, event in rows
        ]

    async def get_event_statistics(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> AttendanceStatisticsResponse:
        participants = await self.get_event_participants(
            event_id=event_id,
            auth_headers=auth_headers,
        )

        total = len(participants)
        present = sum(
            participant.attendance_status is not None
            and participant.attendance_status.value == "PRESENT"
            for participant in participants
        )
        absent = sum(
            participant.attendance_status is not None
            and participant.attendance_status.value == "ABSENT"
            for participant in participants
        )
        unmarked = total - present - absent
        rate = round((present / total) * 100, 2) if total else 0.0

        return AttendanceStatisticsResponse(
            event_id=event_id,
            total_participants=total,
            present_count=present,
            absent_count=absent,
            unmarked_count=unmarked,
            attendance_rate=rate,
        )
