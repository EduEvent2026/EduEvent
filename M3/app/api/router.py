from uuid import UUID
from fastapi import APIRouter, Depends, Query
from app.config import settings
from app.domain.models import Category, EventDetails, EventFilterSort, EventSummary, PageResponse
from app.integrations.module2_client import Module2Client
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/catalog", tags=["Catalog"])


def get_catalog_service() -> CatalogService:
    client = Module2Client(
        base_url=settings.module2_base_url,
        timeout=settings.module2_timeout,
    )
    return CatalogService(m2_client=client)


@router.get("/events", response_model=PageResponse[EventSummary])
async def list_catalog_events(
    params: EventFilterSort = Depends(),
    service: CatalogService = Depends(get_catalog_service),
) -> PageResponse[EventSummary]:
    items, total = await service.get_catalog_events(params)
    return PageResponse(items=items, total=total, page=params.page, size=params.size)


@router.get("/events/{event_id}", response_model=EventDetails)
async def get_catalog_event_details(
    event_id: UUID,
    service: CatalogService = Depends(get_catalog_service),
) -> EventDetails:
    return await service.get_event_details(event_id)


@router.get("/categories", response_model=PageResponse[Category])
async def list_catalog_categories(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    service: CatalogService = Depends(get_catalog_service),
) -> PageResponse[Category]:
    items, total = await service.get_categories(page=page, size=size)
    return PageResponse(items=items, total=total, page=page, size=size)
