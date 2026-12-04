import html
import os
import re
from typing import Dict, Iterable, List, Optional
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from database import get_db
from models import ProductDB

router = APIRouter(tags=["Feeds"])

FRONTEND_BASE_URL = os.getenv(
    "FRONTEND_URL", "https://www.tronix365.in/e-commerse"
).rstrip("/")
BACKEND_BASE_URL = os.getenv(
    "BACKEND_URL", "https://tronix365-e-commerse-lk8l.onrender.com"
).rstrip("/")


def frontend_slug(text: Optional[str]) -> str:
    """Generate canonical product slug matching frontend src/utils/slugify.js."""
    if not text:
        return ""
    s = html.unescape(str(text)).lower().strip()
    s = re.sub(r"&amp;", "", s, flags=re.IGNORECASE)
    s = re.sub(r"&", "", s)
    s = re.sub(r"\.", "-", s)
    s = re.sub(r"_", "-", s)
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[^\w\-]+", "", s)
    s = re.sub(r"\-\-+", "-", s)
    return s.strip("-")


def _is_placeholder_image(url: Optional[str]) -> bool:
    if not url or not isinstance(url, str):
        return True
    lower = url.strip().lower()
    if not lower:
        return True
    return (
        "placehold.co" in lower
        or "no+image" in lower
        or "no image" in lower
        or lower.startswith("data:")
        or "localhost" in lower
        or "127.0.0.1" in lower
    )


def _resolve_public_image(raw_url: Optional[str], backend_url: str) -> Optional[str]:
    if _is_placeholder_image(raw_url):
        return None
    cleaned = raw_url.strip().replace(" ", "%20")
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    return f"{backend_url}/{cleaned.lstrip('/')}"


def _collect_product_images(product: ProductDB, backend_url: str) -> List[str]:
    urls: List[str] = []
    primary = _resolve_public_image(getattr(product, "image", None), backend_url)
    if primary:
        urls.append(primary)
    gallery = getattr(product, "images", None)
    if isinstance(gallery, list):
        for item in gallery:
            if isinstance(item, str):
                resolved = _resolve_public_image(item, backend_url)
                if resolved and resolved not in urls:
                    urls.append(resolved)
    return urls


def _fallback_description(title: str, category: Optional[str]) -> str:
    cat = (category or "Electronics").strip()
    return (
        f"Buy genuine {title} online at Tronix365 India. "
        f"High-quality {cat.lower()} component for prototyping, IoT, robotics, "
        f"and embedded electronics projects with fast pan-India shipping."
    )


def _clean_text(text: str, max_len: int) -> str:
    stripped = re.sub(r"<[^>]+>", " ", html.unescape(text))
    normalized = re.sub(r"\s+", " ", stripped).strip()
    if len(normalized) <= max_len:
        return normalized
    return normalized[: max_len - 3].rstrip() + "..."


def _iter_feed_items(
    products: Iterable[ProductDB],
    frontend_url: str = FRONTEND_BASE_URL,
    backend_url: str = BACKEND_BASE_URL,
) -> List[Dict]:
    """Normalize eligible products once so online and local feeds share identical g:id values."""
    normalized: List[Dict] = []
    seen_ids = set()

    for p in products:
        title = (getattr(p, "title", None) or "").strip()
        price = getattr(p, "price", None)
        is_pending = bool(getattr(p, "is_price_pending", False))

        if not title or is_pending or price is None or float(price) <= 0:
            continue

        slug = frontend_slug(title)
        if not slug:
            continue

        images = _collect_product_images(p, backend_url)
        if not images:
            continue

        raw_sku = (getattr(p, "skv", None) or getattr(p, "sku", None) or "").strip()
        cat = (getattr(p, "category", None) or "Electronics").strip()
        cat_code = re.sub(r"[^A-Za-z]", "", cat).upper()[:3] or "MSC"
        prod_id = getattr(p, "id", None)
        item_id = raw_sku or f"TRX-{cat_code}-{prod_id}"
        if item_id in seen_ids:
            item_id = f"{item_id}-{prod_id}"
        seen_ids.add(item_id)

        raw_desc = (getattr(p, "description", None) or "").strip()
        desc_source = (
            raw_desc if len(raw_desc) >= 30 else _fallback_description(title, cat)
        )

        stock = max(0, int(getattr(p, "stock", 0) or 0))
        tower_only = bool(getattr(p, "tower_order_only", False))
        effective_stock = 0 if tower_only else stock
        availability = "in_stock" if effective_stock > 0 else "out_of_stock"

        normalized.append(
            {
                "id": item_id,
                "title": _clean_text(title, 150),
                "description": _clean_text(desc_source, 5000),
                "link": f"{frontend_url}/product/{slug}",
                "images": images,
                "availability": availability,
                "quantity": effective_stock,
                "price": f"{float(price):.2f} INR",
                "category": cat,
            }
        )

    return normalized


def build_merchant_feed_xml(
    products: Iterable[ProductDB],
    frontend_url: str = FRONTEND_BASE_URL,
    backend_url: str = BACKEND_BASE_URL,
) -> str:
    """Build Google Merchant Center RSS 2.0 XML primary online product feed."""
    items_xml: List[str] = []
    for item in _iter_feed_items(products, frontend_url, backend_url):
        additional_imgs_xml = "".join(
            f"\n      <g:additional_image_link>{xml_escape(img)}</g:additional_image_link>"
            for img in item["images"][1:11]
        )
        items_xml.append(
            f"""    <item>
      <g:id>{xml_escape(item["id"])}</g:id>
      <g:title>{xml_escape(item["title"])}</g:title>
      <g:description>{xml_escape(item["description"])}</g:description>
      <g:link>{xml_escape(item["link"])}</g:link>
      <g:image_link>{xml_escape(item["images"][0])}</g:image_link>{additional_imgs_xml}
      <g:availability>{item["availability"]}</g:availability>
      <g:price>{item["price"]}</g:price>
      <g:condition>new</g:condition>
      <g:brand>Tronix365</g:brand>
      <g:mpn>{xml_escape(item["id"])}</g:mpn>
      <g:identifier_exists>no</g:identifier_exists>
      <g:product_type>{xml_escape(item["category"])}</g:product_type>
      <g:shipping>
        <g:country>IN</g:country>
        <g:service>Standard</g:service>
        <g:price>69.00 INR</g:price>
      </g:shipping>
    </item>"""
        )

    joined_items = "\n".join(items_xml)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n'
        "  <channel>\n"
        "    <title>Tronix365 Product Feed</title>\n"
        f"    <link>{xml_escape(frontend_url)}/</link>\n"
        "    <description>Electronic components, microcontrollers, sensors, and IoT modules from Tronix365 India.</description>\n"
        f"{joined_items}\n"
        "  </channel>\n"
        "</rss>\n"
    )


def build_local_inventory_feed_xml(
    products: Iterable[ProductDB],
    store_code: str,
    frontend_url: str = FRONTEND_BASE_URL,
    backend_url: str = BACKEND_BASE_URL,
) -> str:
    """Build Google Merchant Center Local Product Inventory RSS 2.0 XML feed."""
    clean_store_code = store_code.strip()
    if not clean_store_code:
        raise ValueError("store_code must not be empty")

    items_xml: List[str] = []
    for item in _iter_feed_items(products, frontend_url, backend_url):
        items_xml.append(
            f"""    <item>
      <g:store_code>{xml_escape(clean_store_code)}</g:store_code>
      <g:id>{xml_escape(item["id"])}</g:id>
      <g:availability>{item["availability"]}</g:availability>
      <g:quantity>{item["quantity"]}</g:quantity>
      <g:price>{item["price"]}</g:price>
    </item>"""
        )

    joined_items = "\n".join(items_xml)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n'
        "  <channel>\n"
        "    <title>Tronix365 Local Store Inventory Feed</title>\n"
        f"    <link>{xml_escape(frontend_url)}/</link>\n"
        "    <description>In-store inventory feed for Tronix365 physical shop.</description>\n"
        f"{joined_items}\n"
        "  </channel>\n"
        "</rss>\n"
    )


@router.get("/feed/google-merchant.xml")
@router.get("/google-merchant-feed.xml")
async def get_google_merchant_feed(db: Session = Depends(get_db)):
    """Serve live Google Merchant Center RSS 2.0 XML product feed."""
    products = db.query(ProductDB).order_by(ProductDB.id.asc()).all()
    xml_body = build_merchant_feed_xml(products)
    return Response(
        content=xml_body,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": "public, max-age=1800"},
    )


@router.get("/feed/google-local-inventory.xml")
@router.get("/google-local-inventory-feed.xml")
async def get_google_local_inventory_feed(
    store_code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    """Serve live Google Merchant Center Local Product Inventory RSS 2.0 XML feed."""
    resolved_store_code = (
        store_code or os.getenv("GOOGLE_MERCHANT_STORE_CODE", "")
    ).strip()
    if not resolved_store_code:
        raise HTTPException(
            status_code=400,
            detail=(
                "Missing Google Business Profile store_code. Pass ?store_code=YOUR_CODE "
                "or set GOOGLE_MERCHANT_STORE_CODE in environment."
            ),
        )
    products = db.query(ProductDB).order_by(ProductDB.id.asc()).all()
    xml_body = build_local_inventory_feed_xml(products, resolved_store_code)
    return Response(
        content=xml_body,
        media_type="application/xml; charset=utf-8",
        headers={"Cache-Control": "public, max-age=1800"},
    )
