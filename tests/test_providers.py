import html
import json

import pytest

from app.config import get_settings
from app.providers import get_providers
from app.providers.adzuna import normalize_job as normalize_adzuna
from app.providers.bne import (
    extract_jobs,
    normalize_job as normalize_bne,
)
from app.providers.ciee import (
    matches_keywords,
    normalize_job as normalize_ciee,
)
from app.providers.greenhouse import (
    normalize_job as normalize_greenhouse,
)
from app.providers.utils import (
    format_brl,
    is_allowed_location,
    is_target_location,
    state_abbreviation,
)


def ciee_payload(**overrides):
    payload = {
        "codigoVaga": 6317278,
        "nomeEmpresa": "VTR CONTABILIDADE",
        "areaProfissional": "Contabilidade",
        "bolsaAuxilio": 600,
        "descricao": "Atividades de contabilidade",
        "atividades": [
            "Auxiliar na rotina administrativa",
        ],
        "local": {
            "cidade": "João Pessoa",
            "uf": "PB",
        },
        "horarioEntrada": "13:30:00",
        "horarioSaida": "17:00:00",
        "requisitos": {
            "semestreInicio": 5,
            "semestreFinal": 10,
        },
    }

    payload.update(overrides)
    return payload


def test_normalize_ciee_job():
    job = normalize_ciee(ciee_payload())

    assert job is not None
    assert job["source"] == "ciee"
    assert job["source_id"] == "6317278"
    assert job["title"] == "Estágio em Contabilidade"
    assert job["company"] == "VTR CONTABILIDADE"
    assert job["city"] == "João Pessoa"
    assert job["state"] == "PB"
    assert job["salary"] == "R$ 600,00"
    assert job["modality"] == "presencial"
    assert job["url"].endswith("codigoVaga=6317278")
    assert "Auxiliar na rotina administrativa" in job["description"]


def test_ciee_discards_job_from_another_city():
    job = normalize_ciee(
        ciee_payload(
            local={
                "cidade": "Campina Grande",
                "uf": "PB",
            }
        )
    )

    assert job is None


def test_ciee_accepts_remote_job_from_another_city():
    job = normalize_ciee(
        ciee_payload(
            descricao="Vaga remota de contabilidade",
            local={
                "cidade": "São Paulo",
                "uf": "SP",
            },
        )
    )

    assert job is not None
    assert job["modality"] == "remoto"
    assert job["city"] == "São Paulo"


def test_matches_keywords_accepts_generic_term():
    job = normalize_ciee(ciee_payload())

    assert job is not None
    assert matches_keywords(job, "estágio") is True
    assert matches_keywords(job, "estágio em contabilidade") is True
    assert matches_keywords(job, "direito") is False


def test_target_location_requires_joao_pessoa_pb():
    assert is_target_location(
        "João Pessoa",
        "PB",
        "João Pessoa, PB",
        "João Pessoa",
        "PB",
    ) is True

    assert is_target_location(
        "João Pessoa",
        "RN",
        "Coronel João Pessoa, RN",
        "João Pessoa",
        "PB",
    ) is False

    assert is_target_location(
        None,
        None,
        "João Pessoa, Paraíba",
        "João Pessoa",
        "PB",
    ) is True


def test_allowed_location_accepts_remote_anywhere():
    assert is_allowed_location(
        "São Paulo",
        "SP",
        "São Paulo, SP",
        "João Pessoa",
        "PB",
        "remoto",
    ) is True

    assert is_allowed_location(
        "São Paulo",
        "SP",
        "São Paulo, SP",
        "João Pessoa",
        "PB",
        "presencial",
    ) is False

    assert is_allowed_location(
        None,
        None,
        "Remote, Brazil",
        "João Pessoa",
        "PB",
        "remoto",
    ) is True

    assert is_allowed_location(
        None,
        None,
        "Remote, United States",
        "João Pessoa",
        "PB",
        "remoto",
    ) is False


def test_normalize_adzuna_job():
    job = normalize_adzuna(
        {
            "id": "123",
            "title": "Estágio em Direito",
            "company": {"display_name": "Escritório XPTO"},
            "location": {
                "display_name": "João Pessoa, Paraíba",
            },
            "description": "Atividades jurídicas",
            "redirect_url": "https://example.com/vaga/123",
            "created": "2026-12-01T10:00:00Z",
            "salary_min": 800,
            "salary_max": 1000,
        }
    )

    assert job is not None
    assert job["source"] == "adzuna"
    assert job["company"] == "Escritório XPTO"
    assert job["city"] == "João Pessoa"
    assert job["state"] == "PB"
    assert job["salary"] == "R$ 800,00 a R$ 1.000,00"
    assert job["published_at"] is not None


def test_adzuna_discards_job_from_another_city():
    job = normalize_adzuna(
        {
            "id": "123",
            "title": "Estágio em Direito",
            "location": {
                "display_name": "Recife, Pernambuco",
            },
            "redirect_url": "https://example.com/vaga/123",
        }
    )

    assert job is None


def bne_payload(**overrides):
    payload = {
        "Id": 6261665,
        "Titulo": None,
        "Area": "Administrativo",
        "City": {"Name": "João Pessoa"},
        "StateAbbreviation": "PB",
        "CompanyName": "Confidencial",
        "Confidential": True,
        "MinSalary": 1045.0,
        "MaxSalary": 1045.0,
        "PostDate": "2026-11-18T00:26:22.1Z",
        "ReleaseDate": "2026-11-18T03:26:20Z",
        "JobCode": "V06261665",
        "Url": (
            "https://www.bne.com.br/vaga-de-emprego-na-area-"
            "administrativo-em-joao-pessoa-pb/estagiario/6261665"
        ),
        "GeneralDescription": "Vaga de estágio em João Pessoa.",
        "Home_Office": False,
    }

    payload.update(overrides)
    return payload


def test_extract_bne_jobs_from_html():
    escaped = html.escape(
        json.dumps([bne_payload()])
    )

    page = (
        '<input type="hidden" id="jobInfoLocal" '
        f'value="{escaped}">'
    )

    jobs = extract_jobs(page)

    assert len(jobs) == 1
    assert jobs[0]["Id"] == 6261665


def test_normalize_bne_job_collects_release_date():
    job = normalize_bne(bne_payload())

    assert job is not None
    assert job["source"] == "bne"
    assert job["source_id"] == "6261665"
    assert job["title"] == "Estágio em Administrativo"
    assert job["city"] == "João Pessoa"
    assert job["state"] == "PB"
    assert job["salary"] == "R$ 1.045,00"
    assert job["modality"] == "presencial"
    assert job["published_at"] is not None
    assert job["published_at"].year == 2026


def test_normalize_bne_home_office_is_remote():
    job = normalize_bne(
        bne_payload(Home_Office=True)
    )

    assert job is not None
    assert job["modality"] == "remoto"


def test_bne_discards_job_from_another_city():
    job = normalize_bne(
        bne_payload(
            City={"Name": "Campina Grande"},
        )
    )

    assert job is None


def test_bne_accepts_remote_job_from_another_city():
    job = normalize_bne(
        bne_payload(
            City={"Name": "São Paulo"},
            StateAbbreviation="SP",
            Home_Office=True,
        )
    )

    assert job is not None
    assert job["modality"] == "remoto"
    assert job["city"] == "São Paulo"
    assert job["state"] == "SP"


def greenhouse_payload(**overrides):
    payload = {
        "id": 8222789003,
        "title": "Estágio em Administração",
        "company_name": "Stone",
        "absolute_url": (
            "https://job-boards.greenhouse.io/stone/jobs/8222789003"
        ),
        "location": {"name": "João Pessoa, Paraíba, Brasil"},
        "first_published": "2026-12-03T11:11:58-05:00",
        "updated_at": "2026-12-03T11:11:58-05:00",
    }

    payload.update(overrides)
    return payload


def test_normalize_greenhouse_job_collects_first_published():
    job = normalize_greenhouse(
        greenhouse_payload(),
        "stone",
    )

    assert job is not None
    assert job["source"] == "greenhouse"
    assert job["source_id"] == "stone:8222789003"
    assert job["title"] == "Estágio em Administração"
    assert job["company"] == "Stone"
    assert job["city"] == "João Pessoa"
    assert job["state"] == "PB"
    assert job["modality"] == "presencial"
    assert job["published_at"] is not None
    assert job["published_at"].year == 2026


def test_normalize_greenhouse_job_reads_state_abbreviation():
    job = normalize_greenhouse(
        greenhouse_payload(
            location={"name": "João Pessoa - PB"},
        ),
        "stone",
    )

    assert job is not None
    assert job["city"] == "João Pessoa"
    assert job["state"] == "PB"


def test_normalize_greenhouse_uses_remote_modality():
    job = normalize_greenhouse(
        greenhouse_payload(
            location={"name": "João Pessoa, Paraíba, Brasil (Remoto)"},
        ),
        "stone",
    )

    assert job is not None
    assert job["modality"] == "remoto"


def test_greenhouse_discards_job_from_another_city():
    job = normalize_greenhouse(
        greenhouse_payload(
            location={"name": "São Paulo, São Paulo, Brasil"},
        ),
        "stone",
    )

    assert job is None


def test_state_abbreviation():
    assert state_abbreviation("Paraíba") == "PB"
    assert state_abbreviation("pb") == "PB"
    assert state_abbreviation(None) is None


def test_format_brl():
    assert format_brl(600) == "R$ 600,00"
    assert format_brl(1045.5) == "R$ 1.045,50"
    assert format_brl(None) is None


@pytest.fixture
def provider_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("ADMIN_TOKEN", "test")
    monkeypatch.setenv("BNE_ENABLED", "false")
    monkeypatch.setenv("ADZUNA_APP_ID", "")
    monkeypatch.setenv("ADZUNA_APP_KEY", "")
    monkeypatch.setenv("GREENHOUSE_BOARDS", "")

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_get_providers_filters_requested_sources(provider_env):
    providers = get_providers(["ciee"])

    assert [provider.name for provider in providers] == ["ciee"]


def test_get_providers_rejects_unavailable_source(provider_env):
    with pytest.raises(ValueError, match="Fontes indisponíveis"):
        get_providers(["adzuna"])
