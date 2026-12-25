"""Per-company settings from brands.json. A brand not listed gets the defaults."""
import json
import re
from pathlib import Path

DEFAULT = {"actions": ["reattempt", "address", "prepaid", "rto"], "languages": ["en", "hinglish", "hi", "ta", "te"]}
_file = Path(__file__).with_name("brands.json")
BRANDS = json.loads(_file.read_text(encoding="utf-8")) if _file.exists() else {}


FORMAL = {"en": "Dear customer, ", "hinglish": "Priya grahak, ", "hi": "प्रिय ग्राहक, ", "ta": "அன்புள்ள வாடிக்கையாளரே, ", "te": "గౌరవనీయ కస్టమర్, "}
GREETINGS = ("Hi! ", "Namaste! ", "नमस्ते! ", "வணக்கம்! ", "నమస్తే! ")


def opening(brand: str, language: str, text: str) -> str:
    """Tone "formal" swaps the greeting. The rest of the approved template is untouched."""
    if settings(brand).get("tone") != "formal":
        return text
    for greeting in GREETINGS:
        text = text.removeprefix(greeting)
    return FORMAL[language] + text[:1].lower() + text[1:]


def safe_color(value, default="#0f766e") -> str:
    return value if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else default


def settings(brand: str) -> dict:
    return {**DEFAULT, **BRANDS.get(brand, {})}
