import hashlib

from typing import Any

import httpx

from app.config import get_settings
from app.providers.base import ProviderError
from app.classification import classify_modality
from app.providers.utils import (
    format_brl,
    is_allowed_location,
    normalize,
    parse_date,
)


def _company_name(raw: dict[str, Any]) -> str | None:
    company = raw.get("company")

    if isinstance(company, dict):
        value = company.get("display_name")

    else:
        value = company

    return str(value).strip() if value else None


def _location_name(raw: dict[str, Any]) -> str | None:
    location = raw.get("location")

    if isinstance(location, dict):
        value = location.get("display_name")

    else:
        value = location

    return str(value).strip() if value else None


def _salary(raw: dict[str, Any]) -> str | None:
    minimum = format_brl(raw.get("salary_min"))
    maximum = format_brl(raw.get("salary_max"))

    if minimum and maximum and minimum != maximum:
        return f"{minimum} a {maximum}"

    return minimum or maximum


def normalize_job(
    raw: dict[str, Any],
    target_city: str = "João Pessoa",
    target_state: str = "PB",
) -> dict[str, Any] | None:
    title = str(raw.get("title") or "").strip()

    url = str(
        raw.get("redirect_url") or raw.get("url") or ""
    ).strip()

    if not title or not url.startswith(("https://", "http://")):
        return None

    location = _location_name(raw)
    description = str(
        raw.get("description") or ""
    ).strip() or None

    modality = classify_modality(
        f"{title} {location or ''} {description or ''}"
    )

    if modality == "nao_informado":
        modality = "presencial"

    if not is_allowed_location(
        None,
        None,
        location,
        target_city,
        target_state,
        modality,
    ):
        return None

    company = _company_name(raw)

    source_id = str(raw.get("id") or "").strip()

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
        "source": "adzuna",
        "source_id": source_id[:255],
        "title": title[:500],
        "company": company[:255] if company else None,
        "location": location[:255] if location else None,
        "city": target_city[:120],
        "state": target_state[:80],
        "modality": modality,
        "description": description,
        "salary": _salary(raw),
        "url": url,
        "published_at": parse_date(raw.get("created")),
    }


class AdzunaProvider:
    name = "adzuna"

    async def search(
        self,
        keywords: str,
        page: int,
    ) -> list[dict[str, Any]]:
        settings = get_settings()

        if not (
            settings.adzuna_app_id
            and settings.adzuna_app_key
        ):
            return []

        endpoint = (
            f"{settings.adzuna_base_url.rstrip('/')}"
            f"/br/search/{page}"
        )

        what = keywords

        if "estagio" not in normalize(keywords):
            what = f"estágio {keywords}"

        params = {
            "app_id": settings.adzuna_app_id,
            "app_key": settings.adzuna_app_key,
            "what": what,
            "where": (
                f"{settings.target_city}, "
                f"{settings.target_state}"
            ),
            "results_per_page": 50,
            "content-type": "application/json",
        }

        try:
            async with httpx.AsyncClient(
                timeout=settings.adzuna_timeout_seconds,
            ) as client:
                response = await client.get(
                    endpoint,
                    params=params,
                )

                response.raise_for_status()
                data = response.json()

        except httpx.TimeoutException as exc:
            raise ProviderError(
                "O Adzuna demorou demais para responder."
            ) from exc

        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"O Adzuna retornou HTTP {exc.response.status_code}."
            ) from exc

        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(
                "Não foi possível consultar o Adzuna."
            ) from exc

        results = (
            data.get("results")
            if isinstance(data, dict)
            else None
        )

        if not isinstance(results, list):
            raise ProviderError(
                "Formato de resposta inesperado do Adzuna."
            )

        jobs: list[dict[str, Any]] = []

        for item in results:
            if not isinstance(item, dict):
                continue

            job = normalize_job(
                item,
                settings.target_city,
                settings.target_state,
            )

            if job:
                jobs.append(job)

        return jobs
