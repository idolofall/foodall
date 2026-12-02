from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class ProductCategory(str, Enum):
    ingredients = "ingredients"
    finished_goods = "finished-goods"
    packaging = "packaging"
    equipment = "equipment"
    other = "other"


CATEGORY_LABELS: dict[ProductCategory, str] = {
    ProductCategory.ingredients: "Ингредиенты",
    ProductCategory.finished_goods: "Готовая продукция",
    ProductCategory.packaging: "Упаковка",
    ProductCategory.equipment: "Оборудование",
    ProductCategory.other: "Другое",
}

FieldConfidence = Literal["confirmed", "inferred", "demo", "unknown"]

CONFIDENCE_LABELS: dict[FieldConfidence, str] = {
    "confirmed": "подтверждено",
    "inferred": "inferred",
    "demo": "demo",
    "unknown": "неизвестно",
}


class SupplierContacts(BaseModel):
    phone: str | None = None
    email: str | None = None
    form_url: str | None = None


class SupplierFieldMeta(BaseModel):
    contacts: FieldConfidence = "unknown"
    moq: FieldConfidence = "unknown"
    price_hint: FieldConfidence = "unknown"
    certificates: FieldConfidence = "unknown"
    delivery_terms: FieldConfidence = "unknown"
    notes: FieldConfidence = "unknown"
    regions: FieldConfidence = "confirmed"


class Supplier(BaseModel):
    id: str
    name: str
    categories: list[ProductCategory]
    regions: list[str]
    contacts: SupplierContacts = Field(default_factory=SupplierContacts)
    website: str | None = None
    source: str
    moq: str | None = None
    price_hint: str | None = None
    certificates: list[str] | None = None
    delivery_terms: str | None = None
    notes: str | None = None
    field_meta: SupplierFieldMeta


class SearchResultItem(BaseModel):
    supplier: Supplier
    category_match: bool
    geography_applied: bool
    geography_signal: str


class RankedSupplier(BaseModel):
    supplier: Supplier
    score: int
    rationale: str
    low_confidence: bool


class RankingResponse(BaseModel):
    ranked: list[RankedSupplier]
    ai_mode: Literal["online", "offline"]
    warning: str | None = None
