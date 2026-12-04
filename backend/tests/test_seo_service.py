"""Unit tests for automated SEO description generation."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402
from services.seo_service import (  # noqa: E402
    build_local_seo_description,
    generate_seo_description,
)


def test_build_local_seo_description_extracts_specs_and_chipset():
    desc = build_local_seo_description(
        "ESP32-S3 5V WiFi 4-Channel Relay Board",
        category="Modules",
        specs={"Voltage": "5V DC", "Interface": "WiFi / BLE"},
    )
    assert "ESP32-S3" in desc
    assert "5V" in desc
    assert "4-Channel" in desc
    assert "Voltage: 5V DC" in desc
    assert len(desc) >= 80


def test_generate_seo_description_falls_back_to_template_when_ai_disabled():
    desc, source = generate_seo_description(
        "DHT22 Temperature Sensor 3.3V",
        category="Sensors",
        specs=[{"key": "Accuracy", "value": "±0.5°C"}],
        use_ai=False,
    )
    assert source == "template"
    assert "DHT22" in desc
    assert "Accuracy: ±0.5°C" in desc


def test_generate_seo_description_endpoint_requires_admin_auth():
    client = TestClient(app)
    res = client.post(
        "/products/generate-seo-description",
        json={"title": "ESP32 DevKit V1"},
    )
    assert res.status_code in (401, 403)
