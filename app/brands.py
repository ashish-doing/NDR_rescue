"""Per-company settings from brands.json. A brand not listed gets the defaults."""
import json
from pathlib import Path

DEFAULT = {"actions": ["reattempt", "address", "prepaid", "rto"], "languages": ["en", "hinglish", "hi", "ta"]}
_file = Path(__file__).with_name("brands.json")
BRANDS = json.loads(_file.read_text(encoding="utf-8")) if _file.exists() else {}


def settings(brand: str) -> dict:
    return {**DEFAULT, **BRANDS.get(brand, {})}
