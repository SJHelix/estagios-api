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

    location: str = Field(
        default="Brasil",
        min_length=2,
        max_length=120,
    )

    page: int = Field(
        default=1,
        ge=1,
        le=100,
    )


class ImportResult(BaseModel):
    received: int
    inserted: int
    updated: int
    skipped: int
    message: str
