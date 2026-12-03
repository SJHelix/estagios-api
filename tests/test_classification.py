from app.classification import (
    classify_area,
    classify_modality,
    split_location,
)


def test_classify_remote_modality():
    assert classify_modality(
        "Estágio remoto em programação"
    ) == "remoto"


def test_classify_hybrid_modality():
    assert classify_modality(
        "Vaga híbrida"
    ) == "hibrido"


def test_unknown_modality():
    assert classify_modality(
        "Estágio"
    ) == "nao_informado"


def test_classify_technology_area():
    assert classify_area(
        "Estágio em desenvolvimento de software"
    ) == "tecnologia"


def test_split_location():
    assert split_location(
        "João Pessoa, PB"
    ) == ("João Pessoa", "PB")
