# dostępne operacje

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.repositories import SqlAlchemyAttendanceRepository
from app.schemas import AttendanceMarkRequest, AttendanceResponse
from app.services import AttendanceService


router = APIRouter(
    prefix="/api/v1/attendance",
    tags=["Attendance"],
)


def get_attendance_service(
    db: Session = Depends(get_db),
) -> AttendanceService:

    return AttendanceService(
        db=db,
        repository=SqlAlchemyAttendanceRepository(db),
    )


@router.put("", response_model=AttendanceResponse)
def mark_attendance(
    payload: AttendanceMarkRequest,
    service: AttendanceService = Depends(get_attendance_service),
) -> AttendanceResponse:

    record = service.mark_attendance(payload)

    return AttendanceResponse.model_validate(record)


@router.get("", response_model=list[AttendanceResponse])
def get_event_attendance(
    event_id: UUID = Query(..., alias="eventId"),
    service: AttendanceService = Depends(get_attendance_service),
) -> list[AttendanceResponse]:

    records = service.get_event_attendance(event_id)

    return [
        AttendanceResponse.model_validate(record)
        for record in records
    ]