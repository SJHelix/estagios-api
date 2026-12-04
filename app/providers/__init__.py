from app.config import get_settings
from app.providers.adzuna import AdzunaProvider
from app.providers.base import JobProvider, ProviderError
from app.providers.bne import BneProvider
from app.providers.ciee import CieeProvider
from app.providers.greenhouse import GreenhouseProvider


def _normalize_sources(
    sources: list[str] | None,
) -> list[str] | None:
    if not sources:
        return None

    normalized: list[str] = []

    for item in sources:
        for part in str(item).split(","):
            name = part.strip().lower()

            if name and name not in normalized:
                normalized.append(name)

    return normalized or None


def get_providers(
    sources: list[str] | None = None,
) -> list[JobProvider]:
    settings = get_settings()

    providers: list[JobProvider] = [CieeProvider()]

    if settings.bne_enabled:
        providers.append(BneProvider())

    if settings.adzuna_app_id and settings.adzuna_app_key:
        providers.append(AdzunaProvider())

    if settings.greenhouse_board_tokens:
        providers.append(GreenhouseProvider())

    requested = _normalize_sources(sources)

    if requested is None:
        return providers

    available = {provider.name: provider for provider in providers}
    unavailable = sorted(set(requested) - set(available))

    if unavailable:
        raise ValueError(
            "Fontes indisponíveis: "
            + ", ".join(unavailable)
            + ". Disponíveis: "
            + ", ".join(sorted(available))
        )

    return [
        provider
        for provider in providers
        if provider.name in requested
    ]


__all__ = [
    "AdzunaProvider",
    "BneProvider",
    "CieeProvider",
    "GreenhouseProvider",
    "JobProvider",
    "ProviderError",
    "get_providers",
]
