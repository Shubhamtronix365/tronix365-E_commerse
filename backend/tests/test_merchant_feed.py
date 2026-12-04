"""Unit tests for Google Merchant Center XML product feed."""

import os
import sys
import xml.etree.ElementTree as ET
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402
from routes.feed_routes import build_merchant_feed_xml, frontend_slug  # noqa: E402

G_NS = "{http://base.google.com/ns/1.0}"


def test_frontend_slug_preserves_decimal_dashes():
    assert frontend_slug("0.96 Inch I2C/IIC OLED Display") == "0-96-inch-i2ciic-oled-display"
    assert frontend_slug("4.7K Ohm Resistor & Kit") == "4-7k-ohm-resistor-kit"


def test_build_merchant_feed_xml_filters_and_formats_products():
    products = [
        SimpleNamespace(
            id=1,
            title="0.96 Inch OLED Display",
            description="Crisp white 128x64 I2C OLED display module for Arduino and ESP32.",
            price=185.0,
            category="Displays",
            image="https://res.cloudinary.com/demo/image/upload/oled.webp",
            images=[
                "https://res.cloudinary.com/demo/image/upload/oled.webp",
                "https://res.cloudinary.com/demo/image/upload/oled_back.webp",
            ],
            skv="TRX-OLED-096",
            sku=None,
            stock=12,
            is_price_pending=False,
            tower_order_only=False,
        ),
        SimpleNamespace(
            id=2,
            title="Pending Price Item",
            description="Should be excluded because price is pending.",
            price=100.0,
            category="Sensors",
            image="https://res.cloudinary.com/demo/image/upload/sensor.webp",
            images=[],
            skv="TRX-PEND",
            sku=None,
            stock=5,
            is_price_pending=True,
            tower_order_only=False,
        ),
        SimpleNamespace(
            id=3,
            title="Placeholder Image Item",
            description="Should be excluded because image is a placeholder.",
            price=50.0,
            category="Sensors",
            image="https://placehold.co/400x400",
            images=[],
            skv="TRX-PLACEHOLDER",
            sku=None,
            stock=5,
            is_price_pending=False,
            tower_order_only=False,
        ),
        SimpleNamespace(
            id=4,
            title="Out Of Stock Sensor",
            description="",
            price=99.5,
            category="Sensors",
            image="/uploads/sensor.webp",
            images=[],
            skv=None,
            sku=None,
            stock=0,
            is_price_pending=False,
            tower_order_only=False,
        ),
    ]

    xml_output = build_merchant_feed_xml(
        products,
        frontend_url="https://www.tronix365.in/e-commerse",
        backend_url="https://api.tronix365.in",
    )

    root = ET.fromstring(xml_output)
    items = root.findall("./channel/item")
    assert len(items) == 2

    first = items[0]
    assert first.findtext(f"{G_NS}id") == "TRX-OLED-096"
    assert first.findtext(f"{G_NS}link") == (
        "https://www.tronix365.in/e-commerse/product/0-96-inch-oled-display"
    )
    assert first.findtext(f"{G_NS}price") == "185.00 INR"
    assert first.findtext(f"{G_NS}availability") == "in_stock"
    assert first.findtext(f"{G_NS}identifier_exists") == "no"
    assert (
        first.findtext(f"{G_NS}additional_image_link")
        == "https://res.cloudinary.com/demo/image/upload/oled_back.webp"
    )

    second = items[1]
    assert second.findtext(f"{G_NS}id") == "TRX-SEN-4"
    assert second.findtext(f"{G_NS}image_link") == "https://api.tronix365.in/uploads/sensor.webp"
    assert second.findtext(f"{G_NS}availability") == "out_of_stock"


def test_feed_endpoint_returns_valid_xml():
    client = TestClient(app)
    res = client.get("/feed/google-merchant.xml")
    assert res.status_code == 200
    assert "application/xml" in res.headers["content-type"]
    root = ET.fromstring(res.text)
    assert root.tag == "rss"
    assert root.find("./channel/title") is not None
