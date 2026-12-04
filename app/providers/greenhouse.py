from typing import Any

import httpx

from app.classification import classify_modality
from app.config import get_settings
from app.providers.base import ProviderError
from app.providers.utils import (
    is_target_location,
    matches_keywords,
    parse_date,
    state_abbreviation,
)


def _location_name(raw: dict[str, Any]) -> str | None:
    location = raw.get("location")

    if isinstance(location, dict):
        value = location.get("name")

    elif isinstance(location, str):
        value = location

    else:
        value = None

    return str(value).strip() if value else None


def _split_location(
    location: str | None,
) -> tuple[str | None, str | None]:
    if not location:
        return None, None

    parts = [
        part.strip()
        for part in location.split(",")
        if part.strip()
    ]

    if len(parts) == 1:
        dashed = [
            part.strip()
            for part in parts[0].split(" - ")
            if part.strip()
        ]

        if len(dashed) >= 2:
            return dashed[0], state_abbreviation(dashed[-1])

        return parts[0], None

    candidate = parts[1]

    if candidate.lower() in {"brasil", "brazil"}:
        candidate = None

    return parts[0], state_abbreviation(candidate)


def normalize_job(
    raw: dict[str, Any],
    board_token: str,
    target_city: str = "João Pessoa",
    target_state: str = "PB",
) -> dict[str, Any] | None:
    title = str(raw.get("title") or "").strip()

    url = str(raw.get("absolute_url") or "").strip()

    if not title or not url.startswith(("https://", "http://")):
        return None

    identifier = raw.get("id") or raw.get("internal_job_id")

    if not identifier:
        return None

    location = _location_name(raw)

    if not is_target_location(
        None,
        None,
        location,
        target_city,
        target_state,
    ):
        return None

    city, state = _split_location(location)

    city = city or target_city
    state = state or target_state

    if not is_target_location(
        city,
        state,
        location,
        target_city,
        target_state,
    ):
        return None

    company = str(
        raw.get("company_name") or ""
    ).strip() or board_token

    modality = classify_modality(
        f"{title} {location or ''}"
    )

    # O board não informa a modalidade diretamente; na ausência de
    # indicação de home office/híbrido, tratamos como presencial.
    if modality == "nao_informado":
        modality = "presencial"

    return {
        "source": "greenhouse",
        "source_id": f"{board_token}:{identifier}"[:255],
        "title": title[:500],
        "company": company[:255],
        "location": (location or f"{city}, {state}")[:255],
        "city": city[:120],
        "state": state[:80],
        "modality": modality,
        "description": None,
        "salary": None,
        "url": url,
        "published_at": parse_date(
            raw.get("first_published") or raw.get("updated_at")
        ),
    }


class GreenhouseProvider:
    name = "greenhouse"

    async def search(
        self,
        keywords: str,
        page: int,
    ) -> list[dict[str, Any]]:
        settings = get_settings()

        tokens = settings.greenhouse_board_tokens

        if not tokens:
            return []

        base_url = settings.greenhouse_base_url.rstrip("/")

        jobs: list[dict[str, Any]] = []
        errors: list[str] = []
        succeeded = 0

        async with httpx.AsyncClient(
            timeout=settings.greenhouse_timeout_seconds,
            headers={"Accept": "application/json"},
        ) as client:
            for token in tokens:
                try:
                    response = await client.get(
                        f"{base_url}/{token}/jobs"
                    )

                    response.raise_for_status()
                    data = response.json()

                except httpx.TimeoutException:
                    errors.append(f"{token}: tempo esgotado")
                    continue

                except httpx.HTTPStatusError as exc:
                    errors.append(
                        f"{token}: HTTP "
                        f"{exc.response.status_code}"
                    )
                    continue

                except (httpx.HTTPError, ValueError):
                    errors.append(f"{token}: resposta inválida")
                    continue

                content = (
                    data.get("jobs")
                    if isinstance(data, dict)
                    else None
                )

                if not isinstance(content, list):
                    errors.append(
                        f"{token}: formato inesperado"
                    )
                    continue

                succeeded += 1

                for item in content:
                    if not isinstance(item, dict):
                        continue

                    job = normalize_job(
                        item,
                        token,
                        settings.target_city,
                        settings.target_state,
                    )

                    if job and matches_keywords(job, keywords):
                        jobs.append(job)

        if not succeeded and errors:
            raise ProviderError("; ".join(errors))

        return jobs
