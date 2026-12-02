from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.models import Supplier

DATA_PATH = Path(__file__).parent / "data" / "suppliers.json"


@lru_cache(maxsize=1)
def load_suppliers() -> list[Supplier]:
    raw = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return [Supplier.model_validate(item) for item in raw]


def get_supplier_by_id(supplier_id: str) -> Supplier | None:
    for supplier in load_suppliers():
        if supplier.id == supplier_id:
            return supplier
    return None
