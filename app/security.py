"""Hashing, encryption and PII masking."""
import base64
import hashlib
import hmac
import re

from cryptography.fernet import Fernet

from app import config

_fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(config.SECRET_KEY.encode()).digest()))


def digest(value: str) -> str:
    return hmac.new(config.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def encrypt(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return _fernet.decrypt(value.encode()).decode()


def mask(text: str, names=()) -> str:
    """For stored messages: hide emails, phone numbers and the customer's name."""
    text = re.sub(r"\S+@\S+", "[email]", text)
    text = re.sub(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)", "[phone]", text)
    for part in names:
        if len(part) > 2:
            text = re.sub(re.escape(part), "[name]", text, flags=re.I)
    return text


def mask_for_llm(text: str, names=()) -> str:
    """Stricter: no digits at all leave our server."""
    return re.sub(r"\d", "#", mask(text, names))
