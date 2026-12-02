from __future__ import annotations

from dataclasses import dataclass

from app.catalog import load_suppliers
from app.cities import (
    SUPPORTED_CITIES,
    is_supported_city,
    matching_cities,
    normalize_city,
)
from app.models import ProductCategory, RankingResponse, SearchResultItem, Supplier
from app.ranking import rank_for_contact


class SearchValidationError(ValueError):
    pass


class UnsupportedCityError(SearchValidationError):
    """Город вне whitelist топ-5 — покрытие демо не включает его."""


def _normalize_cities(cities: str | list[str] | None) -> list[str]:
    if cities is None:
        return []
    if isinstance(cities, str):
        raw = [cities] if cities.strip() else []
    else:
        raw = list(cities)
    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw:
        city = normalize_city(item or "")
        if not city or city in seen:
            continue
        seen.add(city)
        normalized.append(city)
    return normalized


def search_suppliers(
    category: str | ProductCategory | None,
    cities: str | list[str] | None = None,
    catalog: list[Supplier] | None = None,
    *,
    region: str | None = None,
) -> list[SearchResultItem]:
    """Поиск по категории и мультивыбору городов whitelist (OR).

    `region` оставлен для совместимости со старыми вызовами (один город).
    """
    if not category:
        raise SearchValidationError("Укажите категорию товара для поиска.")

    category_value = (
        category if isinstance(category, ProductCategory) else ProductCategory(category)
    )

    selected = _normalize_cities(cities)
    if region is not None and not selected:
        selected = _normalize_cities(region)

    if not selected:
        raise SearchValidationError(
            "Выберите хотя бы один город из покрытия "
            "(Москва, Санкт-Петербург, Новосибирск, Екатеринбург, Казань)."
        )

    for city in selected:
        if not is_supported_city(city):
            raise UnsupportedCityError(
                f"Город «{city}» не в покрытии. Поддерживаются: "
                + ", ".join(SUPPORTED_CITIES)
                + "."
            )

    suppliers = catalog if catalog is not None else load_suppliers()
    matched = [s for s in suppliers if category_value in s.categories]

    results: list[SearchResultItem] = []
    for supplier in matched:
        hit_cities = matching_cities(supplier.regions, selected)
        if not hit_cities:
            continue
        geography_signal = (
            f"Совпадение по городам: {', '.join(hit_cities)} "
            f"(регионы поставщика: {', '.join(supplier.regions)})"
        )
        results.append(
            SearchResultItem(
                supplier=supplier,
                category_match=True,
                geography_applied=True,
                geography_signal=geography_signal,
            )
        )

    results.sort(key=lambda item: item.supplier.name)
    return results


@dataclass(frozen=True)
class SearchPageResult:
    """Исход поиска для HTML: роут только рендерит поля."""

    results: list[SearchResultItem] | None
    ranking: RankingResponse | None
    error: str | None
    city_unsupported: bool
    selected_category: str
    selected_cities: list[str]


def prepare_search(category: str, cities: list[str]) -> SearchPageResult:
    """Поиск + ранг с маппингом доменных ошибок в поля шаблона."""
    selected = [str(c).strip() for c in cities if str(c).strip()]
    try:
        results = search_suppliers(category, selected)
        ranking = rank_for_contact(
            results,
            category=ProductCategory(category),
            cities=selected,
        )
        return SearchPageResult(
            results=results,
            ranking=ranking,
            error=None,
            city_unsupported=False,
            selected_category=category,
            selected_cities=selected,
        )
    except UnsupportedCityError as exc:
        return SearchPageResult(
            results=[],
            ranking=None,
            error=str(exc),
            city_unsupported=True,
            selected_category=category,
            selected_cities=selected,
        )
    except SearchValidationError as exc:
        return SearchPageResult(
            results=None,
            ranking=None,
            error=str(exc),
            city_unsupported=False,
            selected_category=category,
            selected_cities=selected,
        )
    except ValueError:
        return SearchPageResult(
            results=None,
            ranking=None,
            error="Некорректная категория товара.",
            city_unsupported=False,
            selected_category=category,
            selected_cities=selected,
        )
