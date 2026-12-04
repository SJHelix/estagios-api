from typing import Any, Protocol, runtime_checkable


class ProviderError(Exception):
    """Erro ao consultar uma fonte de vagas."""


@runtime_checkable
class JobProvider(Protocol):
    name: str

    async def search(
        self,
        keywords: str,
        page: int,
    ) -> list[dict[str, Any]]:
        ...
