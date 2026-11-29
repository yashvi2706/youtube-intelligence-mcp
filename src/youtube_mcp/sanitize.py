"""Neutralise untrusted YouTube text before it reaches an AI client (NFR-4, ADR-0009).

Rules, applied in order: Unicode NFKC normalisation; removal of control, format and
unassigned characters; whitespace collapse; neutralisation of angle brackets, code fences and
leading chat-role labels; truncation to the field limit. Every function is idempotent, so
sanitising twice never changes the result.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

MAX_TITLE = 200
MAX_DESCRIPTION = 1000
MAX_TAG = 100
ELLIPSIS = "..."  # ASCII on purpose: NFKC rewrites U+2026, which would break idempotence

_REMOVED_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})
_LINE_BREAK_CATEGORIES = frozenset({"Zl", "Zp"})
_ROLE_PREFIX_RE = re.compile(r"^(system|assistant|user|human|developer|tool)\s*:", re.IGNORECASE)
_BACKTICK_RUN_RE = re.compile(r"`{3,}")
_SPACES_RE = re.compile(r"\s+")


def _strip_unsafe_characters(text: str) -> str:
    out: list[str] = []
    for ch in text:
        category = unicodedata.category(ch)
        if category in _LINE_BREAK_CATEGORIES or ch in "\t\n\r":
            out.append(" ")
        elif category in _REMOVED_CATEGORIES:
            continue
        else:
            out.append(ch)
    return "".join(out)


def clean_text(value: object, max_len: int) -> str:
    """Return ``value`` as safe, passive, single-line text of at most ``max_len`` characters."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = _strip_unsafe_characters(text)
    text = _SPACES_RE.sub(" ", text).strip()
    text = text.replace("<", "\u2039").replace(">", "\u203a")
    text = _BACKTICK_RUN_RE.sub(lambda m: "'" * len(m.group(0)), text)
    if _ROLE_PREFIX_RE.match(text):
        text = "[quoted] " + text
    if len(text) > max_len:
        text = text[: max_len - len(ELLIPSIS)].rstrip() + ELLIPSIS
    return text


def clean_title(value: object) -> str:
    return clean_text(value, MAX_TITLE)


def clean_description(value: object) -> str:
    return clean_text(value, MAX_DESCRIPTION)


def clean_tags(values: Iterable[object] | None) -> tuple[str, ...]:
    """Sanitise each tag and drop the ones that end up empty."""
    if values is None:
        return ()
    cleaned = (clean_text(v, MAX_TAG) for v in values)
    return tuple(tag for tag in cleaned if tag)


def escape_table_cell(value: str) -> str:
    """Make already-cleaned text safe inside a Markdown table cell."""
    return value.replace("|", "\u2223")


def wrap_untrusted(field: str, cleaned_value: str) -> str:
    """Wrap cleaned text in explicit data boundaries (NFR-4).

    Cleaned text can never contain ``<`` or ``>``, so hostile text cannot forge or close the
    boundary tags.
    """
    safe_field = re.sub(r"[^a-z0-9_]", "", field.lower())
    return f'<untrusted field="{safe_field}">{cleaned_value}</untrusted>'
