from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InternshipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str | None
    location: str | None
    city: str | None
    state: str | None
    modality: str
    area: str
    description: str | None
    salary: str | None
    url: str
    source: str
    published_at: datetime | None
    imported_at: datetime


class InternshipPage(BaseModel):
    items: list[InternshipOut]
    total: int
    page: int
    page_size: int
    pages: int


class ImportRequest(BaseModel):
    keywords: str = Field(
        default="estágio",
        min_length=2,
        max_length=200,
    )

    page: int = Field(
        default=1,
        ge=1,
        le=100,
    )

    sources: list[str] | None = Field(
        default=None,
        description=(
            "Fontes a consultar, ex.: [\"ciee\", \"bne\"]. "
            "Se vazio ou nulo, usa todas as disponíveis."
        ),
    )


class ImportResult(BaseModel):
    received: int
    inserted: int
    updated: int
    skipped: int
    message: str


class SyncedJobOut(BaseModel):
    id: int
    source: str
    source_id: str
    title: str
    company: str | None
    location: str | None
    city: str | None
    state: str | None
    modality: str
    area: str
    description: str | None
    salary: str | None
    url: str
    published_at: datetime | None
    status: str


class SyncResult(BaseModel):
    keywords: str
    sources: list[str]
    received: int
    inserted: int
    updated: int
    skipped: int
    errors: list[str] = Field(default_factory=list)
    items: list[SyncedJobOut]
    message: str
