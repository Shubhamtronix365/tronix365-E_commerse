import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

_KNOWN_CHIPS = [
    "ESP32-S3",
    "ESP32-C3",
    "ESP32",
    "ESP8266",
    "ATmega328P",
    "ATTiny85",
    "STM32",
    "RP2040",
    "L293D",
    "L298N",
    "TB6612FNG",
    "LM35",
    "DHT11",
    "DHT22",
    "BME280",
    "BMP280",
    "TP4056",
    "MAX7219",
    "MPU6050",
    "NE555",
    "HC-SR04",
    "HC-05",
    "HC-06",
    "nRF24L01",
    "SSD1306",
]

_CATEGORY_APPLICATIONS = {
    "Development Boards": (
        "Ideal for custom IoT systems, microcontroller programming, "
        "and smart home automation projects."
    ),
    "Sensors": (
        "Perfect for real-time environment monitoring, telemetry collection, "
        "and robotic sensory inputs."
    ),
    "Modules": (
        "Engineered for clean breadboard integration, wireless communication routing, "
        "or device expansion setups."
    ),
    "Motors": (
        "Optimized for high-torque motion controls, DIY robotics, smart vehicles, "
        "and mechanical assemblies."
    ),
    "Battery": (
        "Provides stable, long-lasting power storage and backup efficiency "
        "for portable smart devices."
    ),
    "Displays": (
        "Enables crisp visual readouts, interactive user interfaces, "
        "and telemetry monitoring dashboards."
    ),
}


def _extract_specs_pairs(specs: Any) -> List[Tuple[str, str]]:
    """Normalize dict, list, or JSON string specs into clean (key, value) pairs."""
    if not specs:
        return []
    parsed = specs
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except Exception:
            return []
    pairs: List[Tuple[str, str]] = []
    if isinstance(parsed, dict):
        for k, v in parsed.items():
            key = str(k).strip()
            val = str(v).strip()
            if key and val:
                pairs.append((key, val))
    elif isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict):
                key = str(item.get("key") or item.get("name") or "").strip()
                val = str(item.get("value") or "").strip()
                if key and val:
                    pairs.append((key, val))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                key = str(item[0]).strip()
                val = str(item[1]).strip()
                if key and val:
                    pairs.append((key, val))
    return pairs


def build_local_seo_description(
    title: str, category: Optional[str] = None, specs: Any = None
) -> str:
    """Generate a rich, deterministic SEO product description from title, category, and specs."""
    clean_title = (title or "Electronic Component").strip()
    cat = (category or "Electronics").strip() or "Electronics"

    voltage_match = re.search(r"(\d+(?:\.\d+)?)\s*[Vv]\b", clean_title)
    size_match = re.search(
        r'(\d+(?:\.\d+)?)\s*(?:mm|cm|inch|")\b', clean_title, re.IGNORECASE
    )
    channel_match = re.search(
        r"(\d+)\s*(?:-[Cc]hannel|[Cc]hannel|[Cc]h)\b", clean_title, re.IGNORECASE
    )

    chip_found = None
    for chip in _KNOWN_CHIPS:
        if re.search(rf"\b{re.escape(chip)}\b", clean_title, re.IGNORECASE):
            chip_found = chip
            break

    voltage_str = (
        f"operating at a stable {voltage_match.group(0)}"
        if voltage_match
        else "with reliable electrical performance"
    )
    extra_parts = [
        f"powered by the {chip_found} chipset" if chip_found else "",
        f"featuring {channel_match.group(0)}" if channel_match else "",
        f"measuring {size_match.group(0)}" if size_match else "",
    ]
    extra_str = ", ".join(part for part in extra_parts if part)
    extra_clause = f", {extra_str}" if extra_str else ""

    desc = (
        f"The {clean_title} is a high-quality {cat.lower()} component "
        f"{voltage_str}{extra_clause}, built for dependable electronics prototyping, "
        f"Arduino and ESP32 compatibility, and embedded hardware projects."
    )

    app_sentence = _CATEGORY_APPLICATIONS.get(
        cat,
        "Perfect for engineering labs, custom PCB designs, robotics builds, and DIY electronics experiments.",
    )
    desc += f" {app_sentence}"

    spec_pairs = _extract_specs_pairs(specs)
    if spec_pairs:
        highlights = "; ".join(f"{k}: {v}" for k, v in spec_pairs[:4])
        desc += f" Key specifications: {highlights}."

    return desc


def generate_seo_description(
    title: str,
    category: Optional[str] = None,
    specs: Any = None,
    use_ai: bool = True,
) -> Tuple[str, str]:
    """
    Generate an SEO-optimized product description using Gemini AI when configured,
    with an instant deterministic template fallback. Returns (description, source).
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if use_ai and api_key:
        try:
            import google.generativeai as genai

            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("models/gemini-flash-latest")
            spec_pairs = _extract_specs_pairs(specs)
            specs_dict: Dict[str, str] = {k: v for k, v in spec_pairs[:10]}

            prompt = (
                "You are an expert technical copywriter and SEO specialist for an Indian "
                'electronics e-commerce store called "Tronix365".\n'
                "Write a clear, unique, SEO-optimized product description for:\n"
                f'- Product Title: "{title.strip()}"\n'
                f'- Category: "{(category or "Electronics").strip()}"\n'
                f"- Specifications: {json.dumps(specs_dict)}\n\n"
                "Rules:\n"
                "1. Mention operating voltage/power, key features, interface/protocol, "
                "and practical electronics/IoT/robotics applications where relevant.\n"
                "2. Keep it 60 to 120 words (3 to 5 clear sentences).\n"
                "3. Do not include prices, shipping claims, HTML, markdown, or surrounding quotes.\n"
                "4. Output ONLY the plain description paragraph."
            )
            response = model.generate_content(prompt, request_options={"timeout": 12.0})
            text = (getattr(response, "text", "") or "").strip().strip("\"'")
            if len(text) >= 40:
                return text, "gemini"
        except Exception:
            pass

    return build_local_seo_description(title, category=category, specs=specs), "template"
