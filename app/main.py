import hmac
import math

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    status,
)

from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.classification import (
    classify_area,
    classify_modality,
    split_location,
)

from app.config import get_settings
from app.database import Base, engine, get_db
from app.models import Internship
from app.providers import ProviderError, get_providers
from app.providers.utils import (
    is_target_location,
    state_abbreviation,
)

from app.schemas import (
    ImportRequest,
    ImportResult,
    InternshipOut,
    InternshipPage,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


settings = get_settings()

app = FastAPI(
    title="Estágios API",
    description="API para coleta e consulta de oportunidades de estágio.",
    version="1.0.0",
    lifespan=lifespan,
)


if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=[
            "Content-Type",
            "X-Admin-Token",
        ],
    )


@app.get("/", tags=["Geral"])
def root():
    return {
        "name": "Estágios API",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health", tags=["Geral"])
def health():
    return {"status": "ok"}


@app.get(
    "/vagas",
    response_model=InternshipPage,
    tags=["Vagas"],
)
def list_internships(
    db: Annotated[Session, Depends(get_db)],
    cidade: str | None = settings.target_city,
    modalidade: str | None = Query(
        default=None,
        pattern="^(presencial|hibrido|remoto|nao_informado)$",
    ),
    area: str | None = None,
    busca: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):

    statement = select(Internship)

    if cidade:
        statement = statement.where(
            or_(
                Internship.city.ilike(f"%{cidade}%"),
                Internship.location.ilike(f"%{cidade}%"),
            )
        )

    if modalidade:
        statement = statement.where(
            Internship.modality == modalidade
        )

    if area:
        statement = statement.where(
            Internship.area.ilike(f"%{area}%")
        )

    if busca:
        term = f"%{busca}%"

        statement = statement.where(
            or_(
                Internship.title.ilike(term),
                Internship.company.ilike(term),
                Internship.description.ilike(term),
            )
        )

    total = db.scalar(
        select(func.count()).select_from(
            statement.subquery()
        )
    ) or 0

    items = db.scalars(
        statement.order_by(
            Internship.published_at.desc().nullslast(),
            Internship.imported_at.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (
            math.ceil(total / page_size)
            if total
            else 0
        ),
    }


@app.get(
    "/vagas/{internship_id}",
    response_model=InternshipOut,
    tags=["Vagas"],
)
def get_internship(
    internship_id: int,
    db: Annotated[Session, Depends(get_db)],
):

    item = db.get(Internship, internship_id)

    if item is None:
        raise HTTPException(
            status_code=404,
            detail="Vaga não encontrada.",
        )

    return item


@app.get("/estatisticas", tags=["Geral"])
def statistics(
    db: Annotated[Session, Depends(get_db)],
):

    location_filter = or_(
        Internship.city.ilike(
            f"%{settings.target_city}%"
        ),
        Internship.location.ilike(
            f"%{settings.target_city}%"
        ),
    )

    total = db.scalar(
        select(func.count())
        .select_from(Internship)
        .where(location_filter)
    ) or 0

    by_modality = db.execute(
        select(
            Internship.modality,
            func.count(),
        )
        .where(location_filter)
        .group_by(Internship.modality)
    ).all()

    by_area = db.execute(
        select(
            Internship.area,
            func.count(),
        )
        .where(location_filter)
        .group_by(Internship.area)
    ).all()

    return {
        "total_vagas": total,
        "por_modalidade": {
            key: count
            for key, count in by_modality
        },
        "por_area": {
            key: count
            for key, count in by_area
        },
    }


@app.post(
    "/admin/importar",
    response_model=ImportResult,
    tags=["Admin"],
)
async def import_internships(
    payload: ImportRequest,
    db: Annotated[Session, Depends(get_db)],
    admin_token: Annotated[
        str | None,
        Header(alias="X-Admin-Token"),
    ] = None,
):

    if not admin_token or not hmac.compare_digest(
        admin_token,
        settings.admin_token,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token administrativo inválido.",
        )

    jobs: list[dict] = []
    provider_errors: list[str] = []

    for provider in get_providers():
        try:
            jobs.extend(
                await provider.search(
                    payload.keywords,
                    payload.page,
                )
            )

        except ProviderError as exc:
            provider_errors.append(
                f"{provider.name}: {exc}"
            )

    if not jobs and provider_errors:
        raise HTTPException(
            status_code=502,
            detail=(
                "Não foi possível consultar as fontes: "
                + "; ".join(provider_errors)
            ),
        )

    # Evita duplicidade quando mais de uma fonte retorna a mesma vaga.
    jobs = list(
        {
            (job.get("source"), job.get("source_id")): job
            for job in jobs
        }.values()
    )

    inserted = 0
    updated = 0
    skipped = 0

    try:
        for job in jobs:

            city = job.get("city")
            state_name = job.get("state")

            if not city or not state_name:
                city, state_name = split_location(
                    job.get("location")
                )

            state_name = state_abbreviation(state_name)

            if not is_target_location(
                city,
                state_name,
                job.get("location"),
                settings.target_city,
                settings.target_state,
            ):
                skipped += 1
                continue

            classification_text = " ".join(
                filter(
                    None,
                    [
                        job.get("title"),
                        job.get("description"),
                        job.get("location"),
                    ],
                )
            )

            job["city"] = city
            job["state"] = state_name

            job["modality"] = (
                job.get("modality")
                or classify_modality(classification_text)
            )

            area = (
                job.get("area")
                or classify_area(job.get("title") or "")
            )

            if area == "nao_informado":
                area = classify_area(classification_text)

            job["area"] = area

            existing = db.scalar(
                select(Internship).where(
                    Internship.source == job["source"],
                    Internship.source_id == job["source_id"],
                )
            )

            if existing:
                for key, value in job.items():
                    setattr(existing, key, value)

                updated += 1

            else:
                db.add(Internship(**job))
                inserted += 1

        db.commit()

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Falha ao salvar as vagas no banco de dados.",
        ) from exc

    message = "Importação concluída."

    if provider_errors:
        message += (
            " Falhas parciais: "
            + "; ".join(provider_errors)
        )

    elif not jobs:
        message = (
            "Nenhuma vaga encontrada em "
            f"{settings.target_city}/{settings.target_state}."
        )

    return ImportResult(
        received=len(jobs),
        inserted=inserted,
        updated=updated,
        skipped=skipped,
        message=message,
    )
