"""Tolerant search tokens for listing search (owner 2026-12-23, pure stdlib)."""
from __future__ import annotations

import re

FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
LATIN = "0123456789"


def _latin_digits(text: str) -> str:
    out = []
    for ch in text:
        if ch in FA_DIGITS:
            out.append(LATIN[FA_DIGITS.index(ch)])
        elif ch in AR_DIGITS:
            out.append(LATIN[AR_DIGITS.index(ch)])
        else:
            out.append(ch)
    return "".join(out)


def _persian_digits(text: str) -> str:
    return "".join(FA_DIGITS[int(ch)] if ch.isdigit() and ch.isascii() else ch for ch in text)


def fold_text(raw) -> str:
    text = str(raw or "")
    text = text.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")
    text = text.replace("\u200c", " ").replace("-", " ").replace("_", " ")
    text = text.replace("ك", "ک").replace("ي", "ی").replace("ى", "ی")
    text = text.lower()
    return " ".join(text.split())


def search_tokens(raw, limit: int = 6) -> list[list[str]]:
    folded = fold_text(raw)[:80]
    words = [word for word in re.split(r"\s+", folded) if word][:limit]
    groups: list[list[str]] = []
    for word in words:
        variants: list[str] = []

        def add(value: str) -> None:
            value = value.strip()
            if value and value not in variants:
                variants.append(value)

        add(word)
        add(_latin_digits(word))
        add(_persian_digits(word))
        groups.append(variants)
    return groups
