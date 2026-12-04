import html
import json
import re

from typing import Any

import httpx

from app.classification import classify_modality
from app.config import get_settings
from app.providers.base import ProviderError
from app.providers.utils import (
    format_brl,
    is_allowed_location,
    join_text,
    matches_keywords,
    parse_date,
    state_abbreviation,
)


JOB_INFO_PATTERN = re.compile(
    r'id="jobInfoLocal"[^>]*value="([^"]*)"',
    re.DOTALL,
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)


def extract_jobs(page_html: str) -> list[dict[str, Any]]:
    match = JOB_INFO_PATTERN.search(page_html)

    if not match:
        return []

    try:
        data = json.loads(html.unescape(match.group(1)))

    except (TypeError, ValueError) as exc:
        raise ProviderError(
            "Não foi possível interpretar as vagas do BNE."
        ) from exc

    if not isinstance(data, list):
        raise ProviderError(
            "Formato de resposta inesperado do BNE."
        )

    return [
        item
        for item in data
        if isinstance(item, dict)
    ]


def _city(raw: dict[str, Any]) -> str | None:
    city = raw.get("City")

    if isinstance(city, dict):
        value = city.get("Name")

    else:
        value = None

    return str(value).strip() if value else None


def _state(raw: dict[str, Any]) -> str | None:
    city = raw.get("City")

    value = raw.get("StateAbbreviation")

    if not value and isinstance(city, dict):
        value = city.get("StateAbbreviation")

    return state_abbreviation(value)


def _title(raw: dict[str, Any]) -> str:
    title = str(raw.get("Titulo") or "").strip()

    if title:
        return title

    area = str(raw.get("Area") or "").strip()

    if area:
        return f"Estágio em {area}"

    function = raw.get("Function")

    if isinstance(function, dict):
        name = str(function.get("Name") or "").strip()

        if name:
            return name.capitalize()

    return "Estágio"


def _description(raw: dict[str, Any]) -> str | None:
    return join_text(
        raw.get("GeneralDescription"),
        raw.get("Requirements"),
        raw.get("Attributions"),
        raw.get("Benefits"),
    )


def _salary(raw: dict[str, Any]) -> str | None:
    minimum = format_brl(raw.get("MinSalary"))
    maximum = format_brl(raw.get("MaxSalary"))

    if minimum and maximum and minimum != maximum:
        return f"{minimum} a {maximum}"

    return minimum or maximum


def normalize_job(
    raw: dict[str, Any],
    target_city: str = "João Pessoa",
    target_state: str = "PB",
) -> dict[str, Any] | None:
    url = str(raw.get("Url") or "").strip()

    if not url.startswith(("https://", "http://")):
        return None

    city = _city(raw)
    state = _state(raw)

    location = (
        f"{city}, {state}"
        if city and state
        else city or state
    )

    description = _description(raw)

    if raw.get("Home_Office") is True:
        modality = "remoto"

    else:
        modality = classify_modality(description or "")

        if modality == "nao_informado":
            modality = "presencial"

    # O BNE informa home office explicitamente; essas vagas podem vir
    # de qualquer cidade do Brasil. As demais continuam restritas à
    # cidade-alvo (João Pessoa/PB).
    if not is_allowed_location(
        city,
        state,
        location,
        target_city,
        target_state,
        modality,
    ):
        return None

    source_id = str(
        raw.get("Id") or raw.get("JobCode") or ""
    ).strip()

    if not source_id:
        return None

    company = str(
        raw.get("CompanyName") or ""
    ).strip() or None

    return {
        "source": "bne",
        "source_id": source_id[:255],
        "title": _title(raw)[:500],
        "company": company[:255] if company else None,
        "location": location[:255] if location else None,
        "city": city[:120] if city else None,
        "state": state[:80] if state else None,
        "modality": modality,
        "description": description,
        "salary": _salary(raw),
        "url": url,
        "published_at": parse_date(
            raw.get("ReleaseDate") or raw.get("PostDate")
        ),
    }


class BneProvider:
    name = "bne"

    async def _fetch_jobs(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        page: int,
        extra_params: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        params = dict(extra_params or {})

        if page > 1:
            params["Page"] = str(page)

        response = await client.get(
            endpoint,
            params=params or None,
        )

        response.raise_for_status()

        return extract_jobs(response.text)

    async def search(
        self,
        keywords: str,
        page: int,
    ) -> list[dict[str, Any]]:
        settings = get_settings()

        if not settings.bne_enabled:
            return []

        base_url = settings.bne_base_url.rstrip("/")

        endpoints: list[tuple[str, dict[str, str]]] = [
            (
                f"{base_url}"
                "/vagas-de-emprego-para-estagiario-em-joao-pessoa-pb",
                {},
            ),
        ]

        # A vitrine nacional com HomeOffice=True devolve apenas vagas
        # remotas, de qualquer cidade do Brasil.
        if settings.bne_remote_enabled:
            endpoints.append(
                (
                    f"{base_url}"
                    "/vagas-de-emprego-para-estagiario/",
                    {"HomeOffice": "True"},
                )
            )

        raw_jobs: list[dict[str, Any]] = []
        errors: list[str] = []
        succeeded = 0

        async with httpx.AsyncClient(
            timeout=settings.bne_timeout_seconds,
            headers={
                "User-Agent": USER_AGENT,
                "Accept-Language": "pt-BR,pt;q=0.9",
            },
            follow_redirects=True,
        ) as client:
            for endpoint, extra_params in endpoints:
                try:
                    raw_jobs.extend(
                        await self._fetch_jobs(
                            client,
                            endpoint,
                            page,
                            extra_params,
                        )
                    )
                    succeeded += 1

                except ProviderError as exc:
                    errors.append(str(exc))

                except httpx.TimeoutException:
                    errors.append(
                        f"{endpoint}: tempo esgotado"
                    )

                except httpx.HTTPStatusError as exc:
                    errors.append(
                        f"{endpoint}: HTTP "
                        f"{exc.response.status_code}"
                    )

                except httpx.HTTPError:
                    errors.append(
                        f"{endpoint}: falha de conexão"
                    )

        if not succeeded and errors:
            raise ProviderError("; ".join(errors))

        jobs: list[dict[str, Any]] = []
        seen: set[str] = set()

        for item in raw_jobs:
            job = normalize_job(
                item,
                settings.target_city,
                settings.target_state,
            )

            if not job:
                continue

            source_id = job["source_id"]

            if source_id in seen:
                continue

            if matches_keywords(job, keywords):
                seen.add(source_id)
                jobs.append(job)

        return jobs
