import re
import unicodedata


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower())

    value = "".join(
        char
        for char in value
        if not unicodedata.combining(char)
    )

    return re.sub(r"\s+", " ", value)


def classify_modality(text: str) -> str:
    value = normalize(text)

    if any(
        term in value
        for term in ("hibrido", "hibrida", "hybrid")
    ):
        return "hibrido"

    if any(
        term in value
        for term in (
            "remoto",
            "remota",
            "remote",
            "home office",
            "work from home",
        )
    ):
        return "remoto"

    if any(
        term in value
        for term in ("presencial", "on-site", "onsite")
    ):
        return "presencial"

    return "nao_informado"


AREA_KEYWORDS = {
    "tecnologia": (
        "ti",
        "tecnologia",
        "desenvolvedor",
        "programador",
        "software",
        "dados",
        "suporte tecnico",
        "infraestrutura",
        "sistemas",
        "devops",
    ),

    "administracao": (
        "administracao",
        "administrativo",
        "gestao",
        "recursos humanos",
        "rh",
        "financeiro",
        "contabilidade",
    ),

    "marketing": (
        "marketing",
        "publicidade",
        "propaganda",
        "social media",
        "comunicacao",
    ),

    "direito": (
        "direito",
        "juridico",
        "advocacia",
    ),

    "engenharia": (
        "engenharia",
        "engenheiro",
        "projetos",
    ),

    "saude": (
        "saude",
        "enfermagem",
        "farmacia",
        "fisioterapia",
        "psicologia",
        "nutricao",
    ),

    "educacao": (
        "pedagogia",
        "educacao",
        "professor",
        "licenciatura",
    ),
}


def classify_area(text: str) -> str:
    value = normalize(text)

    for area, keywords in AREA_KEYWORDS.items():
        for keyword in keywords:
            if re.search(
                rf"\b{re.escape(keyword)}\b",
                value,
            ):
                return area

    return "nao_informado"


def split_location(
    location: str | None,
) -> tuple[str | None, str | None]:

    if not location:
        return None, None

    parts = [
        part.strip()
        for part in location.split(",")
        if part.strip()
    ]

    if len(parts) >= 2:
        return parts[0], parts[-1]

    return (parts[0], None) if parts else (None, None)
