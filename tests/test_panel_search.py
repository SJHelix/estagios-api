import asyncio

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import app.main as main
from app.schemas import ImportRequest


def make_request(cookie: str | None = None) -> Request:
    headers = [(b"accept", b"application/json")]

    if cookie is not None:
        headers.append((b"cookie", cookie.encode()))

    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/painel/buscar",
            "query_string": b"",
            "headers": headers,
        }
    )


@pytest.fixture
def panel_credentials(monkeypatch):
    monkeypatch.setattr(main.settings, "panel_user", "admin")
    monkeypatch.setattr(main.settings, "panel_password", "senha")
    monkeypatch.setattr(main.settings, "panel_session_secret", "")


def test_panel_search_requires_session(panel_credentials):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            main.panel_search(
                ImportRequest(keywords="estágio"),
                db=None,
                request=make_request(),
            )
        )

    assert exc.value.status_code == 401
    assert "Sessão" in exc.value.detail


def test_panel_search_calls_sync(panel_credentials, monkeypatch):
    captured = {}

    async def fake_sync(db, keywords, page, sources):
        captured.update(
            {
                "db": db,
                "keywords": keywords,
                "page": page,
                "sources": sources,
            }
        )

        return {
            "keywords": keywords,
            "sources": sources or ["ciee"],
            "received": 3,
            "inserted": 1,
            "updated": 2,
            "skipped": 0,
            "errors": [],
            "items": [],
            "message": "Busca concluída.",
        }

    monkeypatch.setattr(main, "_sync_jobs", fake_sync)

    token = main._create_panel_session("admin")
    request = make_request(
        cookie=f"{main.PANEL_SESSION_COOKIE}={token}"
    )
    database = object()

    result = asyncio.run(
        main.panel_search(
            ImportRequest(
                keywords="direito",
                page=2,
                sources=["ciee"],
            ),
            db=database,
            request=request,
        )
    )

    assert result["inserted"] == 1
    assert result["updated"] == 2
    assert captured == {
        "db": database,
        "keywords": "direito",
        "page": 2,
        "sources": ["ciee"],
    }
