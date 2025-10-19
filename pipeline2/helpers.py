"""Funzioni di utilità condivise per normalizzare testi e costruire identificativi canale.

Tutti i commenti sono in italiano per fornire contesto immediato a chi mantiene il codice.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from .config import FALLBACK_SUFFIX


def normalize_name(value: str) -> str:
    """Normalizza stringhe per confronti case-insensitive e privi di accenti."""
    if not value:
        return ""
    text = value.strip().lower()
    # Rimuove diacritici (accenti) per confronti uniformi.
    text = "".join(
        char
        for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )
    # Sostituisce la punteggiatura con spazi per facilitare i match fuzzy.
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def slugify(value: str) -> str:
    """Converte un nome in slug adatto a essere parte di un identificativo."""
    slug = normalize_name(value)
    slug = slug.replace(" ", "-")
    return slug if slug else "channel"


def short_hash(value: str, length: int = 6) -> str:
    """Restituisce un hash breve (SHA1) con lunghezza configurabile."""
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:length]


def canonical_fallback_id(display_name: str) -> str:
    """Genera un identificativo canale deterministico quando mancano mappe note."""
    slug = slugify(display_name)
    return f"{slug}-{short_hash(display_name)}{FALLBACK_SUFFIX}"
