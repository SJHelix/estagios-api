import asyncio
import base64
import json

from urllib.parse import urlencode

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import app.main as main


def make_request(
    path: str = "/painel",
    accept: str = "text/html",
    cookie: str | None = None,
) -> Request:
    headers = [(b"accept", accept.encode())]

    if cookie is not None:
        headers.append((b"cookie", cookie.encode()))

    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "query_string": b"",
            "headers": headers,
        }
    )


def make_login_request(
    username: str,
    password: str,
) -> Request:
    body = urlencode(
        {
            "username": username,
            "password": password,
        }
    ).encode()

    sent = False

    async def receive():
        nonlocal sent

        if sent:
            return {
                "type": "http.disconnect",
            }

        sent = True

        return {
            "type": "http.request",
            "body": body,
            "more_body": False,
        }

    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/painel/login",
            "query_string": b"",
            "headers": [
                (
                    b"content-type",
                    b"application/x-www-form-urlencoded",
                ),
                (b"content-length", str(len(body)).encode()),
            ],
        },
        receive=receive,
    )


def make_session_token(username: str, expires: int) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps(
            {
                "u": username,
                "exp": expires,
            },
            separators=(",", ":"),
        ).encode()
    ).decode().rstrip("=")

    return f"{payload}.{main._session_signature(payload)}"


@pytest.fixture
def panel_credentials(monkeypatch):
    monkeypatch.setattr(main.settings, "panel_user", "admin")
    monkeypatch.setattr(main.settings, "panel_password", "senha")
    monkeypatch.setattr(main.settings, "panel_session_secret", "")


def test_panel_requires_configuration(monkeypatch):
    monkeypatch.setattr(main.settings, "panel_user", "")
    monkeypatch.setattr(main.settings, "panel_password", "")

    with pytest.raises(HTTPException) as exc:
        main.dashboard(make_request())

    assert exc.value.status_code == 503
    assert "PANEL_USER" in exc.value.detail


def test_panel_shows_login_form(panel_credentials):
    response = main.dashboard(make_request())

    assert response.status_code == 200
    assert b'action="/painel/login"' in response.body
    assert b'name="password"' in response.body


def test_panel_rejects_wrong_credentials(panel_credentials):
    response = asyncio.run(
        main.panel_login(
            make_login_request("admin", "errada")
        )
    )

    assert response.status_code == 401
    assert b"inv" in response.body
    assert "set-cookie" not in response.headers


def test_panel_login_sets_session_cookie(panel_credentials):
    response = asyncio.run(
        main.panel_login(
            make_login_request("admin", "senha")
        )
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/painel"

    cookie = response.headers["set-cookie"].lower()

    assert main.PANEL_SESSION_COOKIE in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_panel_accepts_valid_session(panel_credentials):
    token = main._create_panel_session("admin")

    response = main.dashboard(
        make_request(
            cookie=f"{main.PANEL_SESSION_COOKIE}={token}"
        )
    )

    assert response.status_code == 200
    assert b"Painel de Est" in response.body


def test_panel_rejects_tampered_session(panel_credentials):
    token = main._create_panel_session("admin") + "x"

    response = main.dashboard(
        make_request(
            cookie=f"{main.PANEL_SESSION_COOKIE}={token}"
        )
    )

    assert response.status_code == 200
    assert b'name="password"' in response.body


def test_panel_rejects_expired_session(panel_credentials):
    token = make_session_token("admin", 0)

    response = main.dashboard(
        make_request(
            cookie=f"{main.PANEL_SESSION_COOKIE}={token}"
        )
    )

    assert response.status_code == 200
    assert b'name="password"' in response.body


def test_panel_ignores_malformed_session(panel_credentials):
    response = main.dashboard(
        make_request(
            cookie=f"{main.PANEL_SESSION_COOKIE}=abc.defé"
        )
    )

    assert response.status_code == 200
    assert b'name="password"' in response.body


def test_logout_clears_cookie(panel_credentials):
    response = main.panel_logout()

    assert response.status_code == 303
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_root_keeps_json_public(panel_credentials):
    payload = main.root(
        make_request(accept="application/json")
    )

    assert payload["name"] == "Estágios API"


def test_root_html_shows_login(panel_credentials):
    response = main.root(make_request(accept="text/html"))

    assert response.status_code == 200
    assert b'action="/painel/login"' in response.body
