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
    state_abbreviation,
)


VACANCY_URL = (
    "https://portal.ciee.org.br/quero-uma-vaga/"
    "?codigoVaga={code}"
)


def _requirements_text(raw: dict[str, Any]) -> str | None:
    requirements = raw.get("requisitos")

    if not isinstance(requirements, dict):
        return None

    parts: list[str] = []

    start = requirements.get("semestreInicio")
    end = requirements.get("semestreFinal")

    if start or end:
        parts.append(
            f"Semestre: {start or '?'} até {end or '?'}"
        )

    schools = requirements.get("escolas")

    if schools:
        parts.append(f"Escolas: {join_text(schools)}")

    return "\n".join(parts) or None


def _description(raw: dict[str, Any]) -> str | None:
    benefits = [
        item.get("beneficio")
        for item in (raw.get("beneficios") or [])
        if isinstance(item, dict) and item.get("beneficio")
    ]

    schedule = None

    if raw.get("horarioEntrada") or raw.get("horarioSaida"):
        schedule = (
            f"Horário: {raw.get('horarioEntrada') or '?'} "
            f"às {raw.get('horarioSaida') or '?'}"
        )

    return join_text(
        raw.get("descricao"),
        raw.get("atividades"),
        _requirements_text(raw),
        benefits and f"Benefícios: {', '.join(benefits)}",
        schedule,
    )


def normalize_job(
    raw: dict[str, Any],
    target_city: str = "João Pessoa",
    target_state: str = "PB",
) -> dict[str, Any] | None:
    code = raw.get("codigoVaga")

    if not code:
        return None

    local = raw.get("local")

    if not isinstance(local, dict):
        local = {}

    city = str(
        local.get("cidade") or target_city
    ).strip()

    state = (
        state_abbreviation(
            local.get("uf") or target_state
        )
        or target_state
    )

    location = f"{city}, {state}" if city and state else city or state

    description = _description(raw)

    remote_flag = any(
        raw.get(key) is True
        or str(raw.get(key) or "").strip().lower()
        in {"true", "sim", "s", "1"}
        for key in ("homeOffice", "remoto")
    )
    remote_metadata = " ".join(
        str(raw.get(key) or "")
        for key in ("modalidade",)
    )
    modality = classify_modality(
        f"{description or ''} {remote_metadata} {'remoto' if remote_flag else ''}"
    )

    # A vitrine do CIEE informa o endereço da vaga; na ausência de
    # indicação de home office, tratamos como presencial.
    if modality == "nao_informado":
        modality = "presencial"

    # Vagas remotas podem vir de qualquer cidade do Brasil; as demais
    # continuam restritas à cidade-alvo (João Pessoa/PB).
    if not is_allowed_location(
        city,
        state,
        location,
        target_city,
        target_state,
        modality,
    ):
        return None

    area = str(
        raw.get("areaProfissional")
        or raw.get("areaAtuacao")
        or ""
    ).strip()

    title = f"Estágio em {area}" if area else "Estágio"

    company = str(
        raw.get("nomeEmpresa") or ""
    ).strip() or None

    salary = format_brl(
        raw.get("bolsaAuxilio") or raw.get("salario")
    )

    return {
        "source": "ciee",
        "source_id": str(code),
        "title": title[:500],
        "company": company[:255] if company else None,
        "location": location[:255] if location else None,
        "city": city[:120] if city else None,
        "state": state[:80] if state else None,
        "modality": modality,
        "description": description,
        "salary": salary,
        "url": VACANCY_URL.format(code=code),
        "published_at": None,
    }


class CieeProvider:
    name = "ciee"

    async def search(
        self,
        keywords: str,
        page: int,
    ) -> list[dict[str, Any]]:
        settings = get_settings()

        endpoint = (
            f"{settings.ciee_base_url.rstrip('/')}"
            "/vagas/vitrine-vaga/publicadas"
        )

        params = {
            "page": max(page - 1, 0),
            "size": 100,
            "sort": "codigoVaga,desc",
            "codigoMunicipio": settings.ciee_city_code,
            "tipoVaga": "ESTAGIO",
        }

        try:
            async with httpx.AsyncClient(
                timeout=settings.ciee_timeout_seconds,
            ) as client:
                response = await client.get(
                    endpoint,
                    params=params,
                )

                response.raise_for_status()
                data = response.json()

        except httpx.TimeoutException as exc:
            raise ProviderError(
                "O CIEE demorou demais para responder."
            ) from exc

        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"O CIEE retornou HTTP {exc.response.status_code}."
            ) from exc

        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(
                "Não foi possível consultar o CIEE."
            ) from exc

        content = (
            data.get("content")
            if isinstance(data, dict)
            else None
        )

        if not isinstance(content, list):
            raise ProviderError(
                "Formato de resposta inesperado do CIEE."
            )

        jobs: list[dict[str, Any]] = []

        for item in content:
            if not isinstance(item, dict):
                continue

            job = normalize_job(
                item,
                settings.target_city,
                settings.target_state,
            )

            if job and matches_keywords(job, keywords):
                jobs.append(job)

        return jobs
