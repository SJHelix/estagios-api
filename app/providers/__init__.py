from app.config import get_settings
from app.providers.adzuna import AdzunaProvider
from app.providers.base import JobProvider, ProviderError
from app.providers.bne import BneProvider
from app.providers.ciee import CieeProvider
from app.providers.greenhouse import GreenhouseProvider


def get_providers() -> list[JobProvider]:
    settings = get_settings()

    providers: list[JobProvider] = [CieeProvider()]

    if settings.bne_enabled:
        providers.append(BneProvider())

    if settings.adzuna_app_id and settings.adzuna_app_key:
        providers.append(AdzunaProvider())

    if settings.greenhouse_board_tokens:
        providers.append(GreenhouseProvider())

    return providers


__all__ = [
    "AdzunaProvider",
    "BneProvider",
    "CieeProvider",
    "GreenhouseProvider",
    "JobProvider",
    "ProviderError",
    "get_providers",
]
