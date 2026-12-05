from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.models import AttendanceStatus


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class AttendanceMarkRequest(CamelModel):
    event_id: UUID
    user_id: UUID
    status: AttendanceStatus
    marked_by_user_id: UUID


class AttendanceResponse(CamelModel):
    id: UUID
    event_id: UUID
    user_id: UUID
    status: AttendanceStatus
    marked_by_user_id: UUID
    marked_at: datetime
    created_at: datetime
    updated_at: datetime

class RegistrationDTO(CamelModel):
    id: UUID
    event_id: UUID
    user_id: UUID
    status: str
    created_at: datetime | None = None

class RegistrationsPageDTO(CamelModel):
    items: list[RegistrationDTO] = Field(default_factory=list)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=100, alias="pageSize", ge=1)
    total_items: int = Field(default=0, alias="totalItems", ge=0)
    total_pages: int = Field(default=0, alias="totalPages", ge=0)

class ParticipantAttendanceResponse(CamelModel):
    registration_id: UUID
    user_id: UUID
    registration_status: str
    attendance_status: AttendanceStatus | None = None
    marked_at: datetime | None = None

class AttendanceHistoryResponse(CamelModel):
    event_id: UUID
    event_title: str
    event_starts_at: datetime
    attendance_status: AttendanceStatus
    marked_at: datetime

class AttendanceStatisticsResponse(CamelModel):
    event_id: UUID
    total_participants: int
    present_count: int
    absent_count: int
    unmarked_count: int
    attendance_rate: float = Field(ge=0, le=100)