import logging
import os

import httpx

logger = logging.getLogger(__name__)


def send_notification(
    token: str, notification_type: str, event_id: str, event_title: str,
    changed: list[dict[str, str]] | None = None,
) -> None:
    """Zleca wysyłkę w M7. Odbiorców ustala M7, a jego awaria nie przerywa operacji w M2."""
    payload = {"type": notification_type, "eventId": event_id, "eventTitle": event_title}
    if changed:
        payload["changed"] = changed

    base_url = os.getenv("NOTIFICATIONS_API_URL", "http://localhost:8007").rstrip("/")
    try:
        response = httpx.post(
            f"{base_url}/notifications", json=payload,
            headers={"Authorization": f"Bearer {token}"}, timeout=3,
        )
        response.raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        logger.warning("Nie wysłano powiadomienia %s dla wydarzenia %s: %s", notification_type, event_id, exc)
