from __future__ import annotations

# Топ-5 городов РФ по населению — фиксированное покрытие демо.
SUPPORTED_CITIES: tuple[str, ...] = (
    "Москва",
    "Санкт-Петербург",
    "Новосибирск",
    "Екатеринбург",
    "Казань",
)

SUPPORTED_CITIES_SET = frozenset(SUPPORTED_CITIES)


def normalize_city(value: str) -> str:
    return value.strip()


def is_supported_city(city: str) -> bool:
    return normalize_city(city) in SUPPORTED_CITIES_SET


def _normalize_for_match(value: str) -> str:
    return value.strip().lower()


def city_matches_regions(regions: list[str], city: str) -> bool:
    """Тот же предикат географии для поиска и ранжирования."""
    needle = _normalize_for_match(city)
    if not needle:
        return False
    for item in regions:
        hay = _normalize_for_match(item)
        if needle == hay or needle in hay or hay in needle:
            return True
    return False


def matching_cities(regions: list[str], cities: list[str]) -> list[str]:
    """Города из запроса, с которыми совпали regions поставщика (OR)."""
    return [city for city in cities if city_matches_regions(regions, city)]
