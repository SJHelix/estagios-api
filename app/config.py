from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    admin_token: str

    # Painel - login por formulário com sessão em cookie assinado.
    panel_user: str = ""
    panel_password: str = ""

    # Opcional. Se vazio, a assinatura da sessão é derivada da senha.
    panel_session_secret: str = ""

    # Localização fixa da busca. A API só coleta estágios nessa cidade/UF.
    target_city: str = "João Pessoa"
    target_state: str = "PB"

    # CIEE - vitrine pública de vagas (não exige chave).
    ciee_base_url: str = "https://api.ciee.org.br"
    ciee_city_code: int = 2507507  # Código IBGE de João Pessoa/PB
    ciee_timeout_seconds: float = 20.0

    # BNE - vitrine pública com data de publicação (não exige chave).
    bne_enabled: bool = True
    bne_base_url: str = "https://www.bne.com.br"
    bne_timeout_seconds: float = 20.0

    # Adzuna - fonte opcional. Só é ativada quando as duas chaves existem.
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_base_url: str = "https://api.adzuna.com/v1/api/jobs"
    adzuna_timeout_seconds: float = 20.0

    # Greenhouse - boards públicos por empresa (não exige chave).
    # Informe os tokens separados por vírgula, ex.: "stone,nubank".
    greenhouse_boards: str = ""
    greenhouse_base_url: str = (
        "https://boards-api.greenhouse.io/v1/boards"
    )
    greenhouse_timeout_seconds: float = 20.0

    cors_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def greenhouse_board_tokens(self) -> list[str]:
        return [
            token.strip()
            for token in self.greenhouse_boards.split(",")
            if token.strip()
        ]

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
