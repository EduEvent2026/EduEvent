from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.auth import (
    ROLE_ADMIN,
    ROLE_ORGANIZER,
    CurrentUser,
    get_current_user,
    require_roles,
)
from app.clients import HttpEventsAPI, HttpRegistrationsAPI
from app.database import get_db
from app.repositories import SqlAlchemyAttendanceRepository
from app.schemas import (
    AttendanceHistoryResponse,
    AttendanceMarkRequest,
    AttendanceResponse,
    AttendanceStatisticsResponse,
    ParticipantAttendanceResponse,
)
from app.services import AttendanceService


router = APIRouter(
    prefix="/api/v1/attendance",
    tags=["Attendance"],
)


def _forward_auth_headers(
    current_user: CurrentUser,
    authorization: str | None,
) -> dict[str, str]:
    """Przekazuje token do usług albo tożsamość w trybie DEV."""
    if authorization:
        return {"Authorization": authorization}

    return {
        "X-Dev-User-Id": current_user.user_id,
        "X-Dev-Roles": ",".join(sorted(current_user.roles)),
    }


def get_attendance_service(
    db: Session = Depends(get_db),
) -> AttendanceService:
    return AttendanceService(
        db=db,
        repository=SqlAlchemyAttendanceRepository(db),
        events_api=HttpEventsAPI(),
        registrations_api=HttpRegistrationsAPI(),
    )


@router.put("", response_model=AttendanceResponse)
async def mark_attendance(
    payload: AttendanceMarkRequest,
    authorization: str | None = Header(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    service: AttendanceService = Depends(get_attendance_service),
) -> AttendanceResponse:
    require_roles(current_user, ROLE_ORGANIZER, ROLE_ADMIN)

    record = await service.mark_attendance(
        payload=payload,
        marked_by_user_id=UUID(current_user.user_id),
        auth_headers=_forward_auth_headers(current_user, authorization),
    )
    return AttendanceResponse.model_validate(record)


@router.get("", response_model=list[AttendanceResponse])
def get_event_attendance(
    event_id: UUID = Query(..., alias="eventId"),
    current_user: CurrentUser = Depends(get_current_user),
    service: AttendanceService = Depends(get_attendance_service),
) -> list[AttendanceResponse]:
    require_roles(current_user, ROLE_ORGANIZER, ROLE_ADMIN)
    records = service.get_event_attendance(event_id)
    return [AttendanceResponse.model_validate(record) for record in records]


@router.get(
    "/participants",
    response_model=list[ParticipantAttendanceResponse],
)
async def get_event_participants(
    event_id: UUID = Query(..., alias="eventId"),
    authorization: str | None = Header(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    service: AttendanceService = Depends(get_attendance_service),
) -> list[ParticipantAttendanceResponse]:
    require_roles(current_user, ROLE_ORGANIZER, ROLE_ADMIN)
    return await service.get_event_participants(
        event_id=event_id,
        auth_headers=_forward_auth_headers(current_user, authorization),
    )


@router.get(
    "/history",
    response_model=list[AttendanceHistoryResponse],
)
def get_my_attendance_history(
    current_user: CurrentUser = Depends(get_current_user),
    service: AttendanceService = Depends(get_attendance_service),
) -> list[AttendanceHistoryResponse]:
    # User może przeglądać własną historię
    return service.get_user_history(UUID(current_user.user_id))


@router.get(
    "/statistics",
    response_model=AttendanceStatisticsResponse,
)
async def get_event_statistics(
    event_id: UUID = Query(..., alias="eventId"),
    authorization: str | None = Header(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    service: AttendanceService = Depends(get_attendance_service),
) -> AttendanceStatisticsResponse:
    require_roles(current_user, ROLE_ORGANIZER, ROLE_ADMIN)
    return await service.get_event_statistics(
        event_id=event_id,
        auth_headers=_forward_auth_headers(current_user, authorization),
    )
