from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, ConfigDict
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