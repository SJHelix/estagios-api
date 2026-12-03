import hashlib

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.config import get_settings


class JoobleError(Exception):
    pass


def parse_date(value: Any) -> datetime | None:
    if not value:
        return None

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(
                value,
                tz=timezone.utc,
            )
        except (OverflowError, OSError, ValueError):
            return None

    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)

        except (TypeError, ValueError, OverflowError):
            return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


def normalize_job(
    raw: dict[str, Any],
) -> dict[str, Any] | None:

    title = str(raw.get("title") or "").strip()

    url = str(
        raw.get("link") or raw.get("url") or ""
    ).strip()

    if not title or not url.startswith(
        ("https://", "http://")
    ):
        return None

    company = str(
        raw.get("company") or ""
    ).strip() or None

    location = str(
        raw.get("location") or ""
    ).strip() or None

    description = str(
        raw.get("snippet")
        or raw.get("description")
        or ""
    ).strip() or None

    salary = str(
        raw.get("salary") or ""
    ).strip() or None

    source_id = str(
        raw.get("id") or ""
    ).strip()

    if not source_id:
        fingerprint = "|".join(
            (
                title.lower(),
                (company or "").lower(),
                url.lower(),
            )
        )

        source_id = hashlib.sha256(
            fingerprint.encode("utf-8")
        ).hexdigest()

    return {
        "source": "jooble",
        "source_id": source_id[:255],
        "title": title[:500],
        "company": company[:255] if company else None,
        "location": location[:255] if location else None,
        "description": description,
        "salary": salary[:255] if salary else None,
        "url": url,
        "published_at": parse_date(
            raw.get("updated") or raw.get("date")
        ),
    }


async def search_jobs(
    keywords: str,
    location: str,
    page: int,
) -> list[dict[str, Any]]:

    settings = get_settings()

    if not settings.jooble_api_key:
        raise JoobleError(
            "JOOBLE_API_KEY não configurada."
        )

    endpoint = (
        f"{settings.jooble_base_url.rstrip('/')}/"
        f"{settings.jooble_api_key}"
    )

    payload = {
        "keywords": keywords,
        "location": location,
        "page": page,
    }

    try:
        async with httpx.AsyncClient(
            timeout=settings.jooble_timeout_seconds
        ) as client:

            response = await client.post(
                endpoint,
                json=payload,
            )

            response.raise_for_status()
            data = response.json()

    except httpx.TimeoutException as exc:
        raise JoobleError(
            "A Jooble demorou demais para responder."
        ) from exc

    except httpx.HTTPStatusError as exc:
        raise JoobleError(
            f"A Jooble retornou HTTP {exc.response.status_code}."
        ) from exc

    except (httpx.HTTPError, ValueError) as exc:
        raise JoobleError(
            "Não foi possível consultar a Jooble."
        ) from exc

    jobs = (
        data.get("jobs")
        if isinstance(data, dict)
        else None
    )

    if not isinstance(jobs, list):
        raise JoobleError(
            "Formato de resposta inesperado da Jooble."
        )

    normalized = []

    for item in jobs:
        if isinstance(item, dict):
            job = normalize_job(item)

            if job:
                normalized.append(job)

    return normalized
  
