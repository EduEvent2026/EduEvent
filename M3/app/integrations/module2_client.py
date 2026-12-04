from typing import Optional
from uuid import UUID
import httpx
from app.api.exceptions import CatalogAPIException
from app.domain.models import Category, EventDetails


class Module2Client:
    def __init__(self, base_url: str, timeout: int = 5) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def _request(self, method: str, path: str, params: Optional[dict] = None) -> httpx.Response:
        url = f"{self._base_url}{path}"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.request(method, url, params=params)
        except httpx.TimeoutException:
            raise CatalogAPIException(503, "MODULE2_UNAVAILABLE", "Module 2 request timed out")
        except httpx.HTTPError:
            raise CatalogAPIException(502, "MODULE2_BAD_GATEWAY", "Failed to communicate with Module 2")

        if response.status_code >= 500:
            raise CatalogAPIException(502, "MODULE2_BAD_GATEWAY", "Module 2 returned a server error")
        return response

    async def get_events(self, page: int = 1, size: int = 100) -> tuple[list[EventDetails], int]:
        response = await self._request("GET", "/events", params={"page": page, "size": size})
        if response.status_code != 200:
            raise CatalogAPIException(502, "MODULE2_BAD_GATEWAY", "Unexpected response from Module 2")
        payload = response.json()
        items = [EventDetails.model_validate(item) for item in payload.get("items", [])]
        total = int(payload.get("total", len(items)))
        return items, total

    async def get_event(self, event_id: UUID) -> Optional[EventDetails]:
        response = await self._request("GET", f"/events/{event_id}")
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise CatalogAPIException(502, "MODULE2_BAD_GATEWAY", "Unexpected response from Module 2")
        return EventDetails.model_validate(response.json())

    async def get_categories(self, page: int = 1, size: int = 20) -> tuple[list[Category], int]:
        response = await self._request("GET", "/categories", params={"page": page, "size": size})
        if response.status_code != 200:
            raise CatalogAPIException(502, "MODULE2_BAD_GATEWAY", "Unexpected response from Module 2")
        payload = response.json()
        items = [Category.model_validate(item) for item in payload.get("items", [])]
        total = int(payload.get("total", len(items)))
        return items, total

    async def get_category(self, category_id: UUID) -> Optional[Category]:
        response = await self._request("GET", f"/categories/{category_id}")
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise CatalogAPIException(502, "MODULE2_BAD_GATEWAY", "Unexpected response from Module 2")
        return Category.model_validate(response.json())
