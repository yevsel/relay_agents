"""Encryption helpers for credentials stored by the application."""

import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken


def _telegram_token_fernet() -> Fernet:
    key = os.getenv("TELEGRAM_TOKEN_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("TELEGRAM_TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("TELEGRAM_TOKEN_ENCRYPTION_KEY is invalid") from exc


def encrypt_telegram_token(token: str) -> str:
    return _telegram_token_fernet().encrypt(token.encode("utf-8")).decode("ascii")


def telegram_token_fingerprint(token: str) -> str:
    """Stable lookup key that does not reveal the Telegram token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def decrypt_telegram_token(token: str) -> str:
    # Keep existing plaintext rows readable during gradual migration. New writes
    # always go through encrypt_telegram_token().
    if not token.startswith("gAAAA"):
        return token
    try:
        return _telegram_token_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError) as exc:
        raise RuntimeError("Stored Telegram token could not be decrypted") from exc
