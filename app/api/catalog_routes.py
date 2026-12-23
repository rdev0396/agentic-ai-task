from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_db
from app.core.auth import SessionUser
from app.core.config import settings
from app.services.catalog import SAMPLE_CSV, import_from_csv, import_from_mock_shop, list_products

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


class MockShopImportRequest(BaseModel):
    limit: int | None = Field(default=None, ge=1, le=100)
    shop_url: str | None = None


@router.get("")
def get_catalog(request: Request, user: SessionUser = Depends(get_current_user)):
    return {"brand_id": user.brand_id, "products": list_products(user.brand_id, database=get_db(request))}


@router.get("/sample-csv")
def sample_csv():
    return PlainTextResponse(SAMPLE_CSV, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=sample_catalog.csv"})


@router.post("/import/mock-shop")
def import_mock_shop(body: MockShopImportRequest, request: Request, user: SessionUser = Depends(get_current_user)):
    try:
        items = import_from_mock_shop(user.brand_id, limit=body.limit, shop_url=body.shop_url or settings.mock_shop_api_url, database=get_db(request))
        return {"imported": len(items), "products": list_products(user.brand_id, database=get_db(request))}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to import from mock.shop: {exc}")


@router.post("/import/csv")
async def import_csv(request: Request, file: UploadFile = File(...), user: SessionUser = Depends(get_current_user)):
    try:
        items = import_from_csv(user.brand_id, (await file.read()).decode("utf-8", errors="replace"), database=get_db(request))
        return {"imported": len(items), "products": list_products(user.brand_id, database=get_db(request))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
