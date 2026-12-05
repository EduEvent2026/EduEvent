import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Mapping
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.config import settings
from app.exceptions import event_not_found_error, external_service_error
from app.schemas import RegistrationDTO, RegistrationsPageDTO

logger = logging.getLogger(__name__)


class EventDTO(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )

    id: UUID
    title: str
    starts_at: datetime
    max_capacity: int
    source_updated_at: datetime


class IEventsAPI(ABC):
    @abstractmethod
    async def get_event_details(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> EventDTO:
        raise NotImplementedError


class IRegistrationsAPI(ABC):
    @abstractmethod
    async def get_event_registrations(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> list[RegistrationDTO]:
        raise NotImplementedError

    @abstractmethod
    async def is_user_registered(
        self,
        event_id: UUID,
        user_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> bool:
        raise NotImplementedError


class HttpEventsAPI(IEventsAPI):
    async def get_event_details(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> EventDTO:
        if settings.dev_mock_external_apis:
            now = datetime.now(timezone.utc)
            return EventDTO(
                id=event_id,
                title="Przykładowe wydarzenie (DEV)",
                starts_at=now,
                max_capacity=2,
                source_updated_at=now,
            )

        url = f"{settings.events_api_url}/api/v1/events/{event_id}"

        try:
            async with httpx.AsyncClient(
                timeout=settings.http_timeout_seconds
            ) as client:
                response = await client.get(url, headers=dict(auth_headers or {}))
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

        try:
            data = response.json()
            now = datetime.now(timezone.utc)
            return EventDTO(
                id=UUID(str(data.get("id", event_id))),
                title=str(data.get("title", data.get("eventTitle", "Wydarzenie"))),
                starts_at=data["startsAt"],
                max_capacity=int(data.get("maxCapacity", data.get("capacity", 0))),
                source_updated_at=data.get("updatedAt") or now,
            )
        except (KeyError, TypeError, ValueError) as exc:
            logger.error("Nieprawidłowa odpowiedź z Modułu 2: %s", exc)
            raise external_service_error("Events") from exc


class HttpRegistrationsAPI(IRegistrationsAPI):
    async def get_event_registrations(
        self,
        event_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> list[RegistrationDTO]:
        if settings.dev_mock_external_apis:
            logger.info("[MOCK] Pominięto pobieranie zapisów z Modułu 4")
            return []

        url = f"{settings.registrations_api_url}/api/v1/registrations"
        headers = dict(auth_headers or {})
        registrations: list[RegistrationDTO] = []
        page = 1

        try:
            async with httpx.AsyncClient(
                timeout=settings.http_timeout_seconds
            ) as client:
                while True:
                    response = await client.get(
                        url,
                        params={
                            "eventId": str(event_id),
                            "status": "MAIN",
                            "page": page,
                            "pageSize": 100,
                        },
                        headers=headers,
                    )

                    response.raise_for_status()
                    result = RegistrationsPageDTO.model_validate(response.json())
                    registrations.extend(
                        item for item in result.items if item.status == "MAIN"
                    )

                    if page >= result.total_pages:
                        break
                    page += 1

        except httpx.RequestError as exc:
            logger.error("Nie udało się połączyć z Modułem 4: %s", exc)
            raise external_service_error("Registrations") from exc
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Moduł 4 zwrócił status HTTP %s",
                exc.response.status_code,
            )
            raise external_service_error("Registrations") from exc
        except (ValueError, TypeError) as exc:
            logger.error("Nieprawidłowa odpowiedź z Modułu 4: %s", exc)
            raise external_service_error("Registrations") from exc

        return registrations

    async def is_user_registered(
        self,
        event_id: UUID,
        user_id: UUID,
        auth_headers: Mapping[str, str] | None = None,
    ) -> bool:
        if settings.dev_mock_external_apis:
            # Tryb mock jest do testów i nie uruchamia M4
            return True

        url = f"{settings.registrations_api_url}/api/v1/registrations"

        try:
            async with httpx.AsyncClient(
                timeout=settings.http_timeout_seconds
            ) as client:
                response = await client.get(
                    url,
                    params={
                        "eventId": str(event_id),
                        "userId": str(user_id),
                        "status": "MAIN",
                        "page": 1,
                        "pageSize": 100,
                    },
                    headers=dict(auth_headers or {}),
                )
                response.raise_for_status()
                result = RegistrationsPageDTO.model_validate(response.json())
        except httpx.RequestError as exc:
            logger.error("Nie udało się połączyć z Modułem 4: %s", exc)
            raise external_service_error("Registrations") from exc
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Moduł 4 zwrócił status HTTP %s",
                exc.response.status_code,
            )
            raise external_service_error("Registrations") from exc
        except (ValueError, TypeError) as exc:
            logger.error("Nieprawidłowa odpowiedź z Modułu 4: %s", exc)
            raise external_service_error("Registrations") from exc

        return any(
            item.user_id == user_id and item.status == "MAIN"
            for item in result.items
        )
