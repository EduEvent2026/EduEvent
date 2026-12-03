from datetime import timezone
from typing import Annotated, Generic, TypeVar
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
T = TypeVar("T")


class CategoryCreate(BaseModel):
    name: CategoryName
    description: str = ""


class CategoryUpdate(BaseModel):
    name: CategoryName = ""
    description: str = ""


class CategoryResponse(CategoryCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class EventCreate(BaseModel):
    category_id: UUID = Field(alias="categoryId")
    title: ShortText
    description: str = ""
    location: ShortText
    start_at: AwareDatetime = Field(alias="startsAt")
    end_at: AwareDatetime = Field(alias="endsAt")
    capacity: int = Field(gt=0)

    @model_validator(mode="after")
    def check_dates(self):
        if self.end_at <= self.start_at:
            raise ValueError("endsAt musi być późniejsze niż startsAt")
        return self


class EventResponse(EventCreate):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    organizer_id: UUID = Field(serialization_alias="organizerId")
    category_name: str = Field(serialization_alias="categoryName")
    status: str

    @field_validator("start_at", "end_at", mode="before")
    @classmethod
    def dates_from_database(cls, value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int
