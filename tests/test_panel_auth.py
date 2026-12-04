import base64

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import app.main as main


def make_request(
    path: str = "/painel",
    accept: str = "text/html",
    authorization: str | None = None,
) -> Request:
    headers = [(b"accept", accept.encode())]

    if authorization is not None:
        headers.append(
            (b"authorization", authorization.encode())
        )

    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "query_string": b"",
            "headers": headers,
        }
    )


def basic_auth(user: str, password: str) -> str:
    token = base64.b64encode(
        f"{user}:{password}".encode()
    ).decode()

    return f"Basic {token}"


@pytest.fixture
def panel_credentials(monkeypatch):
    monkeypatch.setattr(main.settings, "panel_user", "admin")
    monkeypatch.setattr(main.settings, "panel_password", "senha")


def test_panel_requires_configuration(monkeypatch):
    monkeypatch.setattr(main.settings, "panel_user", "")
    monkeypatch.setattr(main.settings, "panel_password", "")

    with pytest.raises(HTTPException) as exc:
        main.dashboard(make_request())

    assert exc.value.status_code == 503
    assert "PANEL_USER" in exc.value.detail


def test_panel_rejects_missing_credentials(panel_credentials):
    with pytest.raises(HTTPException) as exc:
        main.dashboard(make_request())

    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"].startswith("Basic ")


def test_panel_rejects_wrong_password(panel_credentials):
    with pytest.raises(HTTPException) as exc:
        main.dashboard(
            make_request(
                authorization=basic_auth("admin", "errada")
            )
        )

    assert exc.value.status_code == 401


def test_panel_rejects_malformed_authorization(panel_credentials):
    with pytest.raises(HTTPException) as exc:
        main.dashboard(
            make_request(authorization="Basic nao-e-base64")
        )

    assert exc.value.status_code == 401


def test_panel_accepts_valid_credentials(panel_credentials):
    response = main.dashboard(
        make_request(
            authorization=basic_auth("admin", "senha")
        )
    )

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_root_keeps_json_public(panel_credentials):
    payload = main.root(
        make_request(accept="application/json")
    )

    assert payload["name"] == "Estágios API"


def test_root_html_requires_login(panel_credentials):
    with pytest.raises(HTTPException) as exc:
        main.root(make_request(accept="text/html"))

    assert exc.value.status_code == 401
