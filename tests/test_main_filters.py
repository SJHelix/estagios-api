import app.main as main


def make_job(**overrides):
    job = {
        "source": "bne",
        "source_id": "1",
        "title": "Estágio",
        "description": None,
        "location": "São Paulo, SP",
        "city": "São Paulo",
        "state": "SP",
        "modality": "presencial",
        "url": "https://example.com/vaga/1",
    }

    job.update(overrides)
    return job


def test_prepare_jobs_keeps_remote_outside_target_city():
    prepared, skipped = main._prepare_jobs(
        [
            make_job(
                source_id="remota",
                title="Estágio remoto",
                modality="remoto",
            ),
            make_job(
                source_id="presencial",
                modality="presencial",
            ),
        ]
    )

    assert [job["source_id"] for job in prepared] == ["remota"]
    assert prepared[0]["modality"] == "remoto"
    assert skipped == 1


def test_prepare_jobs_infers_remote_from_description():
    prepared, skipped = main._prepare_jobs(
        [
            make_job(
                source_id="remota",
                description="Vaga totalmente remota",
                modality="nao_informado",
            )
        ]
    )

    assert skipped == 0
    assert prepared[0]["modality"] == "remoto"
