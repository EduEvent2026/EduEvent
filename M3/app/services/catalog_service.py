from datetime import timezone
from uuid import UUID
from app.api.exceptions import CatalogAPIException
from app.domain.models import Category, EventDetails, EventFilterSort, EventStatus, EventSummary
from app.integrations.module2_client import Module2Client


class CatalogService:
    def __init__(self, m2_client: Module2Client) -> None:
        self._m2_client = m2_client

    async def get_catalog_events(self, params: EventFilterSort) -> tuple[list[EventSummary], int]:
        if not params.validate_dates() or not params.validate_sorting():
            raise CatalogAPIException(400, "INVALID_QUERY_PARAMS", "Invalid filtering or sorting parameters")

        all_events = await self._fetch_all_events()
        filtered = self._filter_events(all_events, params)
        sorted_events = self._sort_events(filtered, params.sortBy, params.sortOrder)
        paged_events, total = self._paginate_events(sorted_events, params.page, params.size)
        summaries = [self._map_to_summary(event) for event in paged_events]
        return summaries, total

    async def get_event_details(self, event_id: UUID) -> EventDetails:
        event = await self._m2_client.get_event(event_id)
        if event is None or event.status != EventStatus.PUBLISHED:
            raise CatalogAPIException(404, "EVENT_NOT_FOUND", "Event not found or not published")
        return event

    async def get_categories(self, page: int, size: int) -> tuple[list[Category], int]:
        return await self._m2_client.get_categories(page=page, size=size)

    async def _fetch_all_events(self) -> list[EventDetails]:
        page = 1
        size = 100
        collected: list[EventDetails] = []
        while True:
            items, total = await self._m2_client.get_events(page=page, size=size)
            collected.extend(items)
            if len(collected) >= total or not items:
                break
            page += 1
        return collected

    def _map_to_summary(self, event: EventDetails) -> EventSummary:
        return EventSummary(
            id=event.id,
            categoryId=event.categoryId,
            categoryName=event.categoryName,
            title=event.title,
            location=event.location,
            startsAt=event.startsAt,
            endsAt=event.endsAt,
        )

    def _normalize_dt(self, dt):
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    def _filter_events(self, events: list[EventDetails], params: EventFilterSort) -> list[EventDetails]:
        result: list[EventDetails] = []
        query_lower = params.query.strip().lower() if params.query else None
        location_lower = params.location.strip().lower() if params.location else None
        date_from = self._normalize_dt(params.dateFrom) if params.dateFrom else None
        date_to = self._normalize_dt(params.dateTo) if params.dateTo else None

        for event in events:
            if event.status != EventStatus.PUBLISHED:
                continue
            if params.categoryId and event.categoryId != params.categoryId:
                continue
            if query_lower and query_lower not in event.title.lower() and query_lower not in event.description.lower():
                continue
            if location_lower and location_lower not in event.location.lower():
                continue
            starts_at = self._normalize_dt(event.startsAt)
            if date_from and starts_at < date_from:
                continue
            if date_to and starts_at > date_to:
                continue
            result.append(event)
        return result

    def _sort_events(self, events: list[EventDetails], sort_by: str, sort_order: str) -> list[EventDetails]:
        reverse = sort_order == "desc"
        if sort_by == "title":
            return sorted(events, key=lambda e: e.title.lower(), reverse=reverse)
        return sorted(events, key=lambda e: self._normalize_dt(e.startsAt), reverse=reverse)

    def _paginate_events(self, events: list[EventDetails], page: int, size: int) -> tuple[list[EventDetails], int]:
        total = len(events)
        start = (page - 1) * size
        end = start + size
        return events[start:end], total
