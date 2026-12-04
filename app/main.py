import base64
import hashlib
import hmac
import json
import math
import time

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import parse_qs

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    status,
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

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
    is_allowed_location,
    state_abbreviation,
)

from app.schemas import (
    ImportRequest,
    ImportResult,
    InternshipOut,
    InternshipPage,
    SyncResult,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


settings = get_settings()

INDEX_FILE = Path(__file__).resolve().parent.parent / "index.html"
LOGIN_FILE = Path(__file__).resolve().parent.parent / "login.html"
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(
    title="Estágios API",
    description="API para coleta e consulta de oportunidades de estágio.",
    version="1.0.0",
    lifespan=lifespan,
)


if STATIC_DIR.exists():
    app.mount(
        "/static",
        StaticFiles(directory=STATIC_DIR),
        name="static",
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


PANEL_SESSION_COOKIE = "estagios_panel_session"
PANEL_SESSION_MAX_AGE = 12 * 60 * 60  # 12 horas


def _panel_is_configured() -> bool:
    return bool(settings.panel_user and settings.panel_password)


def _require_panel_configured() -> None:
    if not _panel_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Painel não configurado. Defina PANEL_USER e "
                "PANEL_PASSWORD nas variáveis de ambiente."
            ),
        )


def _panel_secret() -> bytes:
    configured = settings.panel_session_secret.strip()

    if configured:
        return configured.encode("utf-8")

    # Sem segredo dedicado, deriva da senha.
    # Trocar a senha invalida todas as sessões existentes.
    return hashlib.sha256(
        f"panel:{settings.panel_password}".encode("utf-8")
    ).digest()


def _session_signature(payload: str) -> str:
    return hmac.new(
        _panel_secret(),
        payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def _create_panel_session(username: str) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps(
            {
                "u": username,
                "exp": int(time.time()) + PANEL_SESSION_MAX_AGE,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    ).decode("ascii").rstrip("=")

    return f"{payload}.{_session_signature(payload)}"


def _panel_authenticated(request: Request) -> bool:
    token = request.cookies.get(PANEL_SESSION_COOKIE)

    if not token or "." not in token:
        return False

    payload, _, signature = token.rpartition(".")

    try:
        signature_ok = hmac.compare_digest(
            signature,
            _session_signature(payload),
        )

    except (TypeError, ValueError):
        return False

    if not signature_ok:
        return False

    try:
        data = json.loads(
            base64.urlsafe_b64decode(
                payload + "=" * (-len(payload) % 4)
            )
        )

    except ValueError:
        return False

    if not isinstance(data, dict):
        return False

    if data.get("u") != settings.panel_user:
        return False

    try:
        expires = int(data.get("exp", 0))
    except (TypeError, ValueError):
        return False

    return expires > int(time.time())


def _cookie_is_secure(request: Request) -> bool:
    forwarded = request.headers.get(
        "x-forwarded-proto",
        "",
    ).split(",")[0].strip().lower()

    return forwarded == "https" or request.url.scheme == "https"


def _login_page(
    error: str | None = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    if not LOGIN_FILE.exists():
        raise HTTPException(
            status_code=500,
            detail="login.html não encontrado.",
        )

    content = LOGIN_FILE.read_text(encoding="utf-8")

    if error:
        error_html = (
            '<p class="login-error" role="alert">'
            + error
            + "</p>"
        )
    else:
        error_html = ""

    return HTMLResponse(
        content.replace("<!--ERRO-->", error_html),
        status_code=status_code,
    )


@app.get("/", tags=["Geral"])
def root(request: Request):
    accept = request.headers.get("accept", "")

    # Navegador recebe o painel; clientes de API continuam recebendo JSON.
    if "text/html" in accept:
        return dashboard(request)

    return {
        "name": "Estágios API",
        "version": "1.0.0",
        "docs": "/docs",
        "painel": "/painel",
    }


@app.get(
    "/painel",
    response_class=HTMLResponse,
    include_in_schema=False,
)
@app.get(
    "/index.html",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def dashboard(request: Request):
    _require_panel_configured()

    if not _panel_authenticated(request):
        return _login_page()

    if not INDEX_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="index.html não encontrado.",
        )

    return HTMLResponse(
        INDEX_FILE.read_text(encoding="utf-8")
    )


@app.post("/painel/login", include_in_schema=False)
async def panel_login(request: Request):
    _require_panel_configured()

    try:
        body = (await request.body()).decode("utf-8")

    except UnicodeDecodeError:
        body = ""

    form = parse_qs(body, keep_blank_values=True)

    username = (form.get("username") or [""])[0]
    password = (form.get("password") or [""])[0]

    # Compara sempre os dois campos para não vazar qual deles falhou.
    user_ok = hmac.compare_digest(
        username.encode("utf-8"),
        settings.panel_user.encode("utf-8"),
    )
    password_ok = hmac.compare_digest(
        password.encode("utf-8"),
        settings.panel_password.encode("utf-8"),
    )

    if not (user_ok and password_ok):
        return _login_page(
            "Usuário ou senha inválidos.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    response = RedirectResponse(
        url="/painel",
        status_code=status.HTTP_303_SEE_OTHER,
    )

    response.set_cookie(
        key=PANEL_SESSION_COOKIE,
        value=_create_panel_session(username),
        max_age=PANEL_SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_cookie_is_secure(request),
        path="/",
    )

    return response


@app.post("/painel/logout", include_in_schema=False)
def panel_logout():
    response = RedirectResponse(
        url="/painel",
        status_code=status.HTTP_303_SEE_OTHER,
    )

    response.delete_cookie(
        key=PANEL_SESSION_COOKIE,
        path="/",
    )

    return response


@app.post(
    "/painel/buscar",
    response_model=SyncResult,
    include_in_schema=False,
)
async def panel_search(
    payload: ImportRequest,
    db: Annotated[Session, Depends(get_db)],
    request: Request,
):
    _require_panel_configured()

    if not _panel_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Sessão do painel expirada. Entre novamente."
            ),
        )

    return await _sync_jobs(
        db,
        payload.keywords,
        payload.page,
        payload.sources,
    )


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
        # A cidade limita apenas presenciais/híbridos. Vagas remotas
        # de qualquer lugar do Brasil continuam disponíveis.
        statement = statement.where(
            or_(
                Internship.city.ilike(f"%{cidade}%"),
                Internship.location.ilike(f"%{cidade}%"),
                Internship.modality == "remoto",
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
        Internship.modality == "remoto",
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


def _require_admin(admin_token: str | None) -> None:
    if not admin_token or not hmac.compare_digest(
        admin_token,
        settings.admin_token,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token administrativo inválido.",
        )


def _prepare_jobs(
    jobs: list[dict],
) -> tuple[list[dict], int]:
    # Evita duplicidade quando mais de uma fonte retorna a mesma vaga.
    unique_jobs = list(
        {
            (job.get("source"), job.get("source_id")): job
            for job in jobs
        }.values()
    )

    prepared: list[dict] = []
    skipped = 0

    for job in unique_jobs:
        city = job.get("city")
        state_name = job.get("state")

        if not city or not state_name:
            city, state_name = split_location(
                job.get("location")
            )

        state_name = state_abbreviation(state_name)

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

        modality = job.get("modality")

        if not modality or modality == "nao_informado":
            modality = classify_modality(classification_text)

        # Vagas remotas podem vir de qualquer cidade do Brasil. As
        # presenciais/híbridas continuam restritas a João Pessoa/PB.
        if not is_allowed_location(
            city,
            state_name,
            job.get("location"),
            settings.target_city,
            settings.target_state,
            modality,
        ):
            skipped += 1
            continue

        job["city"] = city
        job["state"] = state_name
        job["modality"] = modality

        area = (
            job.get("area")
            or classify_area(job.get("title") or "")
        )

        if area == "nao_informado":
            area = classify_area(classification_text)

        job["area"] = area

        prepared.append(job)

    return prepared, skipped


def _synced_job(
    item: Internship,
    job: dict,
    is_new: bool,
) -> dict:
    return {
        "id": item.id,
        "source": job["source"],
        "source_id": job["source_id"],
        "title": job["title"],
        "company": job.get("company"),
        "location": job.get("location"),
        "city": job.get("city"),
        "state": job.get("state"),
        "modality": job["modality"],
        "area": job["area"],
        "description": job.get("description"),
        "salary": job.get("salary"),
        "url": job["url"],
        "published_at": job.get("published_at"),
        "status": "novo" if is_new else "atualizado",
    }


async def _sync_jobs(
    db: Session,
    keywords: str,
    page: int,
    sources: list[str] | None,
) -> dict:
    try:
        providers = get_providers(sources)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    provider_names = [provider.name for provider in providers]

    jobs: list[dict] = []
    provider_errors: list[str] = []
    succeeded = 0

    for provider in providers:
        try:
            jobs.extend(
                await provider.search(keywords, page)
            )
            succeeded += 1

        except ProviderError as exc:
            provider_errors.append(
                f"{provider.name}: {exc}"
            )

    if not succeeded and provider_errors:
        raise HTTPException(
            status_code=502,
            detail=(
                "Não foi possível consultar as fontes: "
                + "; ".join(provider_errors)
            ),
        )

    prepared, skipped = _prepare_jobs(jobs)

    inserted = 0
    updated = 0

    saved: list[tuple[Internship, dict, bool]] = []

    try:
        for job in prepared:
            existing = db.scalar(
                select(Internship).where(
                    Internship.source == job["source"],
                    Internship.source_id == job["source_id"],
                )
            )

            if existing:
                for key, value in job.items():
                    setattr(existing, key, value)

                saved.append((existing, job, False))
                updated += 1

            else:
                item = Internship(**job)
                db.add(item)

                saved.append((item, job, True))
                inserted += 1

        db.flush()

        items = [
            _synced_job(item, job, is_new)
            for item, job, is_new in saved
        ]

        db.commit()

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Falha ao salvar as vagas no banco de dados.",
        ) from exc

    message = "Busca concluída."

    if provider_errors:
        message += (
            " Falhas parciais: "
            + "; ".join(provider_errors)
        )

    elif not prepared:
        message = (
            "Nenhuma vaga encontrada em "
            f"{settings.target_city}/{settings.target_state}."
        )

    return {
        "keywords": keywords,
        "sources": provider_names,
        "received": len(prepared) + skipped,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "errors": provider_errors,
        "items": items,
        "message": message,
    }


@app.get("/fontes", tags=["Busca"])
def list_sources():
    return {
        "fontes": [
            provider.name
            for provider in get_providers()
        ]
    }


@app.post(
    "/admin/buscar",
    response_model=SyncResult,
    tags=["Admin"],
)
async def search_and_sync(
    payload: ImportRequest,
    db: Annotated[Session, Depends(get_db)],
    admin_token: Annotated[
        str | None,
        Header(alias="X-Admin-Token"),
    ] = None,
):
    _require_admin(admin_token)

    return await _sync_jobs(
        db,
        payload.keywords,
        payload.page,
        payload.sources,
    )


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
    _require_admin(admin_token)

    result = await _sync_jobs(
        db,
        payload.keywords,
        payload.page,
        payload.sources,
    )

    return ImportResult(
        received=result["received"],
        inserted=result["inserted"],
        updated=result["updated"],
        skipped=result["skipped"],
        message=result["message"],
    )
