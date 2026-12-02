from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.catalog import get_supplier_by_id, load_suppliers
from app.cities import SUPPORTED_CITIES
from app.models import CATEGORY_LABELS, CONFIDENCE_LABELS, ProductCategory
from app.ranking import close_openai_client, format_contacts, get_openai_client
from app.search import prepare_search

load_dotenv()

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.globals["category_labels"] = CATEGORY_LABELS
templates.env.globals["confidence_labels"] = CONFIDENCE_LABELS
templates.env.globals["supported_cities"] = list(SUPPORTED_CITIES)
templates.env.globals["format_contacts"] = format_contacts


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Прогрев shared-клиента при наличии ключа; без ключа — offline.
    get_openai_client()
    try:
        yield
    finally:
        close_openai_client()


app = FastAPI(title="foodall", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def _ai_key_configured() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def _openai_base_url() -> str | None:
    value = (os.getenv("OPENAI_BASE_URL") or "").strip()
    return value or None


def _template_context(**kwargs):
    base = {
        "categories": list(ProductCategory),
        "supported_cities": list(SUPPORTED_CITIES),
        "ai_key_configured": _ai_key_configured(),
        "openai_base_url": _openai_base_url(),
        "format_contacts": format_contacts,
    }
    base.update(kwargs)
    return base


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        _template_context(
            results=None,
            ranking=None,
            error=None,
            city_unsupported=False,
            selected_category="ingredients",
            selected_cities=["Москва"],
            searched=False,
        ),
    )


@app.post("/search", response_class=HTMLResponse)
async def search(request: Request) -> HTMLResponse:
    form = await request.form()
    category = str(form.get("category") or "")
    selected_cities = [str(v) for v in form.getlist("cities") if str(v).strip()]
    outcome = prepare_search(category, selected_cities)
    return templates.TemplateResponse(
        request,
        "index.html",
        _template_context(
            results=outcome.results,
            ranking=outcome.ranking,
            error=outcome.error,
            city_unsupported=outcome.city_unsupported,
            selected_category=outcome.selected_category,
            selected_cities=outcome.selected_cities,
            searched=True,
        ),
    )


@app.get("/suppliers/{supplier_id}", response_class=HTMLResponse)
def supplier_dossier(request: Request, supplier_id: str) -> HTMLResponse:
    supplier = get_supplier_by_id(supplier_id)
    if not supplier:
        return templates.TemplateResponse(
            request,
            "not_found.html",
            {"message": "Поставщик не найден"},
            status_code=404,
        )
    return templates.TemplateResponse(
        request,
        "dossier.html",
        {"supplier": supplier},
    )


@app.get("/api/suppliers")
def api_suppliers() -> dict:
    return {"count": len(load_suppliers()), "suppliers": load_suppliers()}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=True,
    )
