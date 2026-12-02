from __future__ import annotations

import json
import os
from typing import Any

from app.cities import matching_cities
from app.models import (
    ProductCategory,
    RankedSupplier,
    RankingResponse,
    SearchResultItem,
    Supplier,
)


def has_any_contact(supplier: Supplier) -> bool:
    contacts = supplier.contacts
    return bool(contacts.phone or contacts.email or contacts.form_url)


def contact_lines(supplier: Supplier) -> list[str]:
    """Человекочитаемые контакты из каталога (без выдумок)."""
    contacts = supplier.contacts
    lines: list[str] = []
    if contacts.phone:
        lines.append(f"тел. {contacts.phone}")
    if contacts.email:
        lines.append(f"email {contacts.email}")
    if contacts.form_url:
        lines.append(f"форма/сайт {contacts.form_url}")
    return lines


def format_contacts(supplier: Supplier) -> str:
    lines = contact_lines(supplier)
    return "; ".join(lines) if lines else "контакты неизвестны"


def enrichment_completeness(supplier: Supplier) -> float:
    fields = [
        supplier.moq,
        supplier.price_hint,
        "yes" if supplier.certificates else None,
        supplier.delivery_terms,
        supplier.notes,
    ]
    known = sum(1 for field in fields if field)
    return known / len(fields)


def _normalize_cities_arg(
    cities: list[str] | None,
    region: str | None,
) -> list[str]:
    """Список городов для score; `region` — совместимость со старыми вызовами."""
    if cities is not None:
        return [c.strip() for c in cities if c and str(c).strip()]
    if region is not None and region.strip():
        # Один город или уже склеенная строка — для legacy тестов с одним городом.
        if "," in region:
            return [part.strip() for part in region.split(",") if part.strip()]
        return [region.strip()]
    return []


def score_supplier(
    supplier: Supplier,
    *,
    category: ProductCategory,
    cities: list[str] | None = None,
    region: str | None = None,
) -> tuple[int, bool, list[str]]:
    facts: list[str] = []
    score = 0
    selected = _normalize_cities_arg(cities, region)

    if category in supplier.categories:
        score += 40
        facts.append(f"категория «{category.value}»")

    if selected:
        hit_cities = matching_cities(supplier.regions, selected)
        if hit_cities:
            score += 25
            facts.append(f"регион {', '.join(supplier.regions)}")
        else:
            facts.append("география слабо совпадает")
    else:
        facts.append("регион в запросе не указан")

    if has_any_contact(supplier):
        score += 20
        facts.append(f"контакты: {format_contacts(supplier)}")
    else:
        facts.append("контакты неизвестны")

    enrich = enrichment_completeness(supplier)
    score += round(enrich * 15)
    if enrich >= 0.6:
        facts.append("достаточно коммерческих данных")
    else:
        facts.append("мало коммерческих данных")

    low_confidence = (
        not has_any_contact(supplier)
        or supplier.field_meta.contacts == "unknown"
        or enrich < 0.4
    )
    return score, low_confidence, facts


def build_rule_rationale(
    supplier: Supplier,
    facts: list[str],
    low_confidence: bool,
) -> str:
    # Короткое «почему» без имени, score и контактов — они уже на карточке.
    why_bits = [
        fact
        for fact in facts
        if not fact.startswith("контакты:")
        and fact != "контакты неизвестны"
    ][:2]
    if why_bits:
        text = "; ".join(why_bits) + "."
        text = text[0].upper() + text[1:]
    else:
        text = "Подходит по текущему запросу."
    if low_confidence:
        text += " Данных мало — перепроверьте перед звонком."
    elif not has_any_contact(supplier):
        text += " Контактов в каталоге нет."
    return text


def rank_suppliers_deterministic(
    results: list[SearchResultItem],
    *,
    category: ProductCategory,
    cities: list[str] | None = None,
    region: str | None = None,
) -> list[RankedSupplier]:
    selected = _normalize_cities_arg(cities, region)
    ranked: list[RankedSupplier] = []
    for item in results:
        score, low_confidence, facts = score_supplier(
            item.supplier,
            category=category,
            cities=selected,
        )
        ranked.append(
            RankedSupplier(
                supplier=item.supplier,
                score=score,
                rationale=build_rule_rationale(item.supplier, facts, low_confidence),
                low_confidence=low_confidence,
            )
        )

    ranked.sort(key=lambda item: (-item.score, item.supplier.name))
    return ranked


LLM_TOP_N = 5
LLM_TIMEOUT_SECONDS = float(os.getenv("OPENAI_TIMEOUT", "8"))

_openai_client: Any | None = None


def get_openai_client() -> Any | None:
    """Shared OpenAI-клиент на процесс; None если ключа нет."""
    global _openai_client
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    if _openai_client is not None:
        return _openai_client
    from openai import OpenAI

    base_url = (os.getenv("OPENAI_BASE_URL") or "").strip() or None
    _openai_client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=1,
    )
    return _openai_client


def reset_openai_client() -> None:
    """Сброс для тестов / lifespan shutdown."""
    global _openai_client
    _openai_client = None


def close_openai_client() -> None:
    global _openai_client
    client = _openai_client
    _openai_client = None
    if client is None:
        return
    close = getattr(client, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _generate_llm_rationales(
    ranked: list[RankedSupplier],
    *,
    category: ProductCategory,
    cities: list[str],
) -> tuple[list[str], bool]:
    rule_rationales = [item.rationale for item in ranked]
    client = get_openai_client()
    if client is None or not ranked:
        return rule_rationales, False

    top = ranked[:LLM_TOP_N]
    region_label = ", ".join(cities) if cities else None
    payload: list[dict[str, Any]] = [
        {
            "id": item.supplier.id,
            "name": item.supplier.name,
            "score": item.score,
            "categories": [c.value for c in item.supplier.categories],
            "regions": item.supplier.regions,
            "has_contacts": has_any_contact(item.supplier),
            "moq": item.supplier.moq,
            "delivery_terms": item.supplier.delivery_terms,
            "certificates": item.supplier.certificates or [],
            "notes": item.supplier.notes,
            "focus": (item.supplier.notes or "")[:160],
        }
        for item in top
    ]

    try:
        completion = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            temperature=0.3,
            response_format={"type": "json_object"},
            timeout=LLM_TIMEOUT_SECONDS,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Ты помощник закупщика food. Для каждого поставщика напиши "
                        "1 короткое предложение на русском: почему связаться с ним первым. "
                        "Не повторяй имя компании, score, телефоны, email и URL — они уже на карточке. "
                        "Опирайся только на переданные факты (категория, регион, notes, moq). "
                        "Не выдумывай данные. Верни JSON "
                        '{"rationales": ["...", "..."]} той же длины и порядка '
                        f"(ровно {len(top)} строк)."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "category": category.value,
                            "region": region_label,
                            "cities": cities,
                            "suppliers": payload,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        )
        content = completion.choices[0].message.content or ""
        parsed = json.loads(content)
        if isinstance(parsed, list):
            llm_list = parsed
        else:
            llm_list = parsed.get("rationales") or []

        if not isinstance(llm_list, list) or not llm_list:
            return rule_rationales, False

        rationales: list[str] = []
        for index, item in enumerate(ranked):
            # LLM пишет только top-N; хвост всегда остаётся на правилах.
            if (
                index < len(top)
                and index < len(llm_list)
                and isinstance(llm_list[index], str)
                and llm_list[index].strip()
            ):
                rationales.append(llm_list[index].strip())
            else:
                rationales.append(item.rationale)
        return rationales, True
    except Exception:
        return rule_rationales, False


def rank_for_contact(
    results: list[SearchResultItem],
    *,
    category: ProductCategory,
    cities: list[str] | None = None,
    region: str | None = None,
) -> RankingResponse:
    selected = _normalize_cities_arg(cities, region)
    ranked = rank_suppliers_deterministic(
        results,
        category=category,
        cities=selected,
    )
    rationales, used_ai = _generate_llm_rationales(
        ranked,
        category=category,
        cities=selected,
    )
    with_text = [
        item.model_copy(update={"rationale": rationales[index]})
        for index, item in enumerate(ranked)
    ]
    any_low = any(item.low_confidence for item in with_text)
    return RankingResponse(
        ranked=with_text,
        ai_mode="online" if used_ai else "offline",
        warning=(
            "Часть рекомендаций основана на неполных или демо-данных. "
            "Проверьте контакты перед outreach."
            if any_low
            else None
        ),
    )
