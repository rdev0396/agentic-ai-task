from __future__ import annotations

import csv
import io
import json
import uuid
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.core.database import Database, db as default_db, utc_now
from app.services.media import download_product_image, safe_filename

MOCK_SHOP_GRAPHQL = """
query GetCatalog($first: Int!, $after: String) {
  products(first: $first, after: $after) {
    pageInfo { hasNextPage endCursor }
    edges { node { id title description tags productType createdAt
      priceRange { minVariantPrice { amount currencyCode } }
      images(first: 2) { edges { node { url altText } } } } }
  }
}"""

SAMPLE_CSV = (
    "external_id,title,price,currency,tags,product_type,description,image_url,created_at\n"
    'luma-001,Nordic Ceramic Pour-Over,68.00,USD,"home,coffee,new",Kitchen,"Matte stoneware coffee dripper.",'
    f"{settings.sample_csv_image_url},2026-11-10T10:00:00Z\n"
)


def upsert_products(brand_id: str, items: list[dict[str, Any]], database: Database | None = None) -> list[dict[str, Any]]:
    target, now, saved = database or default_db, utc_now(), []
    with target.transaction(immediate=True) as conn:
        for it in items:
            ext_id = str(it["external_id"]).strip()
            ex = conn.execute("SELECT id, local_image_path FROM products WHERE brand_id = ? AND external_id = ?", (brand_id, ext_id)).fetchone()
            tags = [t.strip() for t in it["tags"].split(",") if t.strip()] if isinstance(it.get("tags"), str) else (it.get("tags") or [])
            pid, local = (ex["id"] if ex else str(uuid.uuid4())), str(it.get("local_image_path") or (ex["local_image_path"] if ex else ""))
            conn.execute(
                "INSERT INTO products (id, brand_id, external_id, title, description, price, currency, tags_json, product_type, image_url, local_image_path, created_at, imported_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(brand_id, external_id) DO UPDATE SET title=excluded.title, description=excluded.description, price=excluded.price, "
                "currency=excluded.currency, tags_json=excluded.tags_json, image_url=excluded.image_url, imported_at=excluded.imported_at, "
                "local_image_path=CASE WHEN excluded.local_image_path!='' THEN excluded.local_image_path ELSE products.local_image_path END",
                (pid, brand_id, ext_id, str(it["title"]).strip()[:180], str(it.get("description") or "").strip()[:1000],
                 float(it.get("price") or 0), str(it.get("currency") or "USD")[:8], json.dumps(tags),
                 str(it.get("product_type") or "")[:80], str(it.get("image_url") or ""), local, str(it.get("created_at") or now), now),
            )
            saved.append({"id": pid, "external_id": ext_id, "title": str(it["title"]).strip(), "price": float(it.get("price") or 0), "currency": str(it.get("currency") or "USD"), "tags": tags, "local_image_path": local})
    return saved


def import_from_mock_shop(brand_id: str, limit: int | None = None, shop_url: str | None = None, download_images: bool = True, database: Database | None = None) -> list[dict[str, Any]]:
    url = (shop_url or settings.mock_shop_api_url).strip()
    if not url:
        raise ValueError("MOCK_SHOP_API_URL is not configured in .env")
    max_items = 100 if limit is None else max(1, min(limit, 100))
    edges, after = [], None
    with httpx.Client(timeout=25.0, follow_redirects=True) as client:
        while len(edges) < max_items:
            page_size = min(25, max_items - len(edges))
            resp = client.post(url, json={"query": MOCK_SHOP_GRAPHQL, "variables": {"first": page_size, "after": after}})
            resp.raise_for_status()
            block = resp.json().get("data", {}).get("products", {})
            batch = block.get("edges", [])
            edges.extend(batch)
            page_info = block.get("pageInfo") or {}
            if not batch or not page_info.get("hasNextPage") or not page_info.get("endCursor"):
                break
            after = page_info["endCursor"]
    edges = edges[:max_items]
    items = []
    for edge in edges:
        n = edge.get("node") or {}
        pr = (n.get("priceRange") or {}).get("minVariantPrice") or {}
        img_url = ((n.get("images") or {}).get("edges") or [{}])[0].get("node", {}).get("url", "")
        ext_id = n.get("id") or str(uuid.uuid4())
        items.append({"external_id": ext_id, "title": n.get("title") or "Untitled", "description": n.get("description") or "", "price": float(pr.get("amount") or 0), "currency": pr.get("currencyCode") or "USD", "tags": n.get("tags") or [], "product_type": n.get("productType") or "", "image_url": img_url, "local_image_path": download_product_image(brand_id, ext_id, img_url) if (download_images and img_url) else "", "created_at": n.get("createdAt") or utc_now()})
    return upsert_products(brand_id, items, database=database)


def import_from_csv(brand_id: str, csv_text: str, download_images: bool = True, database: Database | None = None) -> list[dict[str, Any]]:
    items = []
    for idx, row in enumerate(csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))):
        norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        title = norm.get("title") or norm.get("name") or ""
        if not title:
            continue
        ext_id = norm.get("external_id") or norm.get("id") or norm.get("sku") or f"csv-{idx+1}-{safe_filename(title)[:8]}"
        try:
            price = float((norm.get("price", "0").replace("$", "").replace(",", "").strip()) or 0)
        except ValueError:
            price = 0.0
        img_url = norm.get("image_url") or norm.get("image") or ""
        items.append({"external_id": ext_id, "title": title, "description": norm.get("description") or "", "price": price, "currency": norm.get("currency") or "USD", "tags": norm.get("tags") or "", "product_type": norm.get("product_type") or "", "image_url": img_url, "local_image_path": download_product_image(brand_id, ext_id, img_url) if (download_images and img_url) else "", "created_at": norm.get("created_at") or utc_now()})
    if not items:
        raise ValueError("CSV contained no valid product rows (expected a 'title' column).")
    return upsert_products(brand_id, items, database=database)


def list_products(brand_id: str, database: Database | None = None) -> list[dict[str, Any]]:
    with (database or default_db).readonly() as conn:
        rows = conn.execute("SELECT * FROM products WHERE brand_id = ? ORDER BY imported_at DESC, title ASC", (brand_id,)).fetchall()
    return [{**dict(r), "tags": json.loads(r["tags_json"] or "[]"), "has_local_image": bool(r["local_image_path"] and Path(r["local_image_path"]).exists())} for r in rows]
