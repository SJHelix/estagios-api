import re
import unicodedata

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any


GENERIC_KEYWORDS = {
    "estagio",
    "estagiario",
    "estagiaria",
    "vaga",
    "vagas",
    "de",
    "da",
    "do",
    "das",
    "dos",
    "em",
    "na",
    "no",
    "nas",
    "nos",
    "para",
    "com",
}


STATE_NAMES = {
    "AC": "acre",
    "AL": "alagoas",
    "AP": "amapa",
    "AM": "amazonas",
    "BA": "bahia",
    "CE": "ceara",
    "DF": "distrito federal",
    "ES": "espirito santo",
    "GO": "goias",
    "MA": "maranhao",
    "MT": "mato grosso",
    "MS": "mato grosso do sul",
    "MG": "minas gerais",
    "PA": "para",
    "PB": "paraiba",
    "PR": "parana",
    "PE": "pernambuco",
    "PI": "piaui",
    "RJ": "rio de janeiro",
    "RN": "rio grande do norte",
    "RS": "rio grande do sul",
    "RO": "rondonia",
    "RR": "roraima",
    "SC": "santa catarina",
    "SP": "sao paulo",
    "SE": "sergipe",
    "TO": "tocantins",
}


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower())

    value = "".join(
        char
        for char in value
        if not unicodedata.combining(char)
    )

    return re.sub(r"\s+", " ", value).strip()


def keyword_tokens(keywords: str) -> list[str]:
    tokens = normalize(keywords).split()

    return [
        token
        for token in tokens
        if token not in GENERIC_KEYWORDS
    ]


def matches_keywords(
    job: dict[str, Any],
    keywords: str,
) -> bool:
    tokens = keyword_tokens(keywords)

    if not tokens:
        return True

    text = normalize(
        " ".join(
            filter(
                None,
                [
                    job.get("title"),
                    job.get("company"),
                    job.get("description"),
                    job.get("area"),
                ],
            )
        )
    )

    return all(
        re.search(rf"\b{re.escape(token)}\b", text)
        for token in tokens
    )


def parse_date(value: Any) -> datetime | None:
    if not value:
        return None

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(
                value,
                tz=timezone.utc,
            )
        except (OverflowError, OSError, ValueError):
            return None

    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)

        except (TypeError, ValueError, OverflowError):
            return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


def format_brl(value: Any) -> str | None:
    if value is None or value == "":
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    formatted = f"{number:,.2f}"
    formatted = (
        formatted
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )

    return f"R$ {formatted}"


def join_text(*values: Any) -> str | None:
    parts: list[str] = []

    for value in values:
        if not value:
            continue

        if isinstance(value, (list, tuple, set)):
            parts.extend(
                str(item).strip()
                for item in value
                if str(item).strip()
            )

        elif isinstance(value, dict):
            parts.extend(
                f"{key}: {item}"
                for key, item in value.items()
                if item not in (None, "", [], {})
            )

        else:
            text = str(value).strip()

            if text:
                parts.append(text)

    return "\n".join(parts) or None


def state_abbreviation(value: str | None) -> str | None:
    if not value:
        return None

    upper = value.strip().upper()

    if upper in STATE_NAMES:
        return upper

    normalized = normalize(value)

    for abbreviation, name in STATE_NAMES.items():
        if normalized == name:
            return abbreviation

    return value.strip()


def state_matches(
    state: str | None,
    location: str | None,
    target_state: str,
) -> bool:
    target = normalize(target_state)
    state_value = normalize(state or "")
    location_value = normalize(location or "")

    if not target:
        return True

    candidates = (state_value, location_value)

    if any(target in candidate for candidate in candidates):
        return True

    full_name = STATE_NAMES.get(target_state.upper(), "")

    if full_name and any(
        full_name in candidate
        for candidate in candidates
    ):
        return True

    # Se nenhuma UF foi informada, não descarta a vaga.
    if not state_value and not any(
        re.search(rf"\b{abbr.lower()}\b", location_value)
        for abbr in STATE_NAMES
    ):
        return True

    return False


def is_target_location(
    city: str | None,
    state: str | None,
    location: str | None,
    target_city: str,
    target_state: str,
) -> bool:
    target_city_value = normalize(target_city)
    city_value = normalize(city or "")
    location_value = normalize(location or "")

    if city_value:
        if target_city_value not in city_value:
            return False

    elif target_city_value not in location_value:
        return False

    return state_matches(state, location, target_state)


def is_allowed_location(
    city: str | None,
    state: str | None,
    location: str | None,
    target_city: str,
    target_state: str,
    modality: str | None,
) -> bool:
    """Aceita qualquer vaga remota do Brasil; as demais ficam na cidade-alvo."""

    if modality == "remoto":
        normalized_state = state_abbreviation(state)
        normalized_location = normalize(location or "")
        return bool(
            normalized_state in STATE_NAMES
            or re.search(r"\b(brasil|brazil)\b", normalized_location)
        )

    return is_target_location(
        city,
        state,
        location,
        target_city,
        target_state,
    )
