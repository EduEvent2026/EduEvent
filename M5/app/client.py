import os
from datetime import date, datetime, timezone

import requests

from .interfaces import IEventsAPI
from .models import Event, _parse_to_datetime

EVENTS_PATH = "/api/v1/events"
PAGE_SIZE = 100
LIST_FIELD = "items"
TOTAL_FIELD = "total"
SIZE_FIELD = "size"

F_ID = "id"
F_TITLE = "title"
F_START = "startsAt"
F_END = "endsAt"
F_LOCATION = "location"
F_STATUS = "status"
F_CATEGORY_NAME = "categoryName"
F_HOST_NAME = "organizerName"

VISIBLE_STATUSES = {"PUBLISHED", "CANCELLED"}
MAX_PAGES = 200

class EventsApiError(Exception):
    """Moduł 2 jest niedostępny albo zwrócił niepoprawne dane."""


class EventsApiClient:
    """Pobiera wszystkie wydarzenia z Modułu 2 (po stronach) i filtruje je do zakresu dat."""

    def __init__(
        self,
        base_url: str | None = None,
        events_api: IEventsAPI | None = None,
        timeout: float = 5.0,
        use_mock: bool | None = None,
    ) -> None:
        self._base_url = (base_url or os.getenv("EVENTS_API_URL", "http://m2:8000")).rstrip("/")
        self._events_api = events_api
        self._timeout = timeout
        if use_mock is None:
            self._use_mock = os.getenv("USE_MOCK_EVENTS", "false").lower() == "true"
        else:
            self._use_mock = use_mock

    def fetch_events(self, from_date: date, to_date: date) -> list[Event]:
        if self._events_api is not None:
            try:
                return self._events_api.get_events(from_date, to_date)
            except Exception as exc:
                raise EventsApiError("Błąd podczas pobierania wydarzeń z IEventsAPI.") from exc

        if self._use_mock:
            return self._get_mock_events(from_date, to_date)

        try:
            events = [self._to_event(item) for item in self._get_all(EVENTS_PATH)]
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise EventsApiError(f"Niepoprawne dane wydarzenia z Modułu 2: {exc}") from exc

        return [e for e in events if e.status in VISIBLE_STATUSES and self._in_range(e, from_date, to_date)]

    @staticmethod
    def _in_range(event: Event, from_date: date, to_date: date) -> bool:
        return event.start.date() <= to_date and event.end.date() >= from_date

    @staticmethod
    def _to_event(item: dict) -> Event:
        return Event(
            id=str(item[F_ID]),
            title=item[F_TITLE],
            start=_parse_to_datetime(item[F_START]),
            end=_parse_to_datetime(item[F_END]),
            location=item.get(F_LOCATION, ""),
            category=item.get(F_CATEGORY_NAME, ""),
            host=item.get(F_HOST_NAME, ""),
            status=item.get(F_STATUS, ""),
        )

    def _get_all(self, path: str) -> list[dict]:
        """Pobiera wszystkie strony listy z M2 (odpowiedź: items, total, page, size)."""
        items: list[dict] = []
        page = 1
        while page <= MAX_PAGES:
            payload = self._get_json(path, {"page": page, "size": PAGE_SIZE})
            if isinstance(payload, list):
                return payload
            if not isinstance(payload, dict) or not isinstance(payload.get(LIST_FIELD), list):
                raise EventsApiError("Nieoczekiwany format odpowiedzi z Modułu 2.")
            batch = payload[LIST_FIELD]
            items.extend(batch)
            try:
                total = int(payload[TOTAL_FIELD])
                size = int(payload.get(SIZE_FIELD, PAGE_SIZE))
            except (KeyError, TypeError, ValueError) as exc:
                raise EventsApiError("Niepoprawne stronicowanie w odpowiedzi Modułu 2.") from exc
            if not batch or page * size >= total:
                break
            page += 1
        return items

    def _get_json(self, path: str, params: dict):
        try:
            response = requests.get(f"{self._base_url}{path}", params=params, timeout=self._timeout)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            raise EventsApiError(f"Błąd komunikacji z Modułem 2: {exc}") from exc

    @staticmethod
    def _get_mock_events(from_date: date, to_date: date) -> list[Event]:
        mid_date = from_date + (to_date - from_date) // 2
        sample_events = [
            Event(
                id="mock-1", title="Wykład z Inżynierii Oprogramowania",
                start=datetime(mid_date.year, mid_date.month, mid_date.day, 9, 15, tzinfo=timezone.utc),
                end=datetime(mid_date.year, mid_date.month, mid_date.day, 10, 45, tzinfo=timezone.utc),
                location="Aula A1", category="Wykład", host="dr Jan Kowalski", status="PUBLISHED",
            ),
            Event(
                id="mock-2", title="Laboratorium: Docker i Mikroserwisy",
                start=datetime(mid_date.year, mid_date.month, mid_date.day, 13, 0, tzinfo=timezone.utc),
                end=datetime(mid_date.year, mid_date.month, mid_date.day, 14, 30, tzinfo=timezone.utc),
                location="Sala 204", category="Laboratorium", host="mgr Anna Nowak", status="PUBLISHED",
            ),
        ]
        return [e for e in sample_events if from_date <= e.start.date() <= to_date]