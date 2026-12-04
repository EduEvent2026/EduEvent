import logging
from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict

from app.config import settings
from app.exceptions import event_not_found_error, external_service_error

logger = logging.getLogger(__name__)


class EventDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: UUID
    title: str
    starts_at: datetime
    max_capacity: int


class RegistrationDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: UUID
    event_id: UUID
    user_id: UUID
    status: str


class IEventsAPI(ABC):
    @abstractmethod
    async def get_event_details(
        self,
        event_id: UUID,
        auth_header: str | None = None,
    ) -> EventDTO:
        raise NotImplementedError


class IRegistrationsAPI(ABC):
    @abstractmethod
    async def is_user_registered(
        self,
        event_id: UUID,
        user_id: UUID,
        auth_header: str | None = None,
    ) -> bool:
        raise NotImplementedError


class HttpEventsAPI(IEventsAPI):
    async def get_event_details(
        self,
        event_id: UUID,
        auth_header: str | None = None,
    ) -> EventDTO:
        if getattr(settings, "dev_mock_external_apis", False):
            return EventDTO(
                id=event_id,
                title="Przykładowe wydarzenie (DEV)",
                starts_at=datetime.now(),
                max_capacity=getattr(settings, "dev_default_event_capacity", 2),
            )

        base_url = getattr(settings, "events_api_url", "http://events:8002")
        timeout = getattr(settings, "http_timeout_seconds", 5.0)
        url = f"{base_url}/api/v1/events/{event_id}"
        headers = {"Authorization": auth_header} if auth_header else {}

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(url, headers=headers)
        except httpx.RequestError as exc:
            logger.error("Nie udało się połączyć z Modułem 2: %s", exc)
            raise external_service_error("Events") from exc

        if response.status_code == 404:
            raise event_not_found_error()

        if response.status_code != 200:
            logger.error(
                "Moduł 2 zwrócił nieoczekiwany status: %s",
                response.status_code,
            )
            raise external_service_error("Events")

        data = response.json()
        return EventDTO(
            id=UUID(str(data.get("id", event_id))),
            title=str(data.get("title", data.get("eventTitle", "Wydarzenie"))),
            starts_at=data["startsAt"],
            max_capacity=int(data["maxCapacity"]),
        )


class HttpRegistrationsAPI(IRegistrationsAPI):
    async def is_user_registered(
        self,
        event_id: UUID,
        user_id: UUID,
        auth_header: str | None = None,
    ) -> bool:
        if getattr(settings, "dev_mock_external_apis", False):
            return True

        base_url = getattr(
            settings,
            "registrations_api_url",
            "http://registrations:8004",
        )
        timeout = getattr(settings, "http_timeout_seconds", 5.0)
        url = f"{base_url}/api/v1/registrations"
        params = {
            "eventId": str(event_id),
            "userId": str(user_id),
            "page": 1,
            "pageSize": 100,
        }
        headers = {"Authorization": auth_header} if auth_header else {}

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    url,
                    params=params,
                    headers=headers,
                )
        except httpx.RequestError as exc:
            logger.error("Nie udało się połączyć z Modułem 4: %s", exc)
            raise external_service_error("Registrations") from exc

        if response.status_code != 200:
            logger.error(
                "Moduł 4 zwrócił nieoczekiwany status: %s",
                response.status_code,
            )
            raise external_service_error("Registrations")

        data = response.json()
        registrations = data.get("items", [])
        return any(
            item.get("status") in ("MAIN", "RESERVE")
            for item in registrations
        )