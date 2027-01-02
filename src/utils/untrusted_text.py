"""Escape free text for Qt's HTML-capable labels, tooltips and messages.

Pure string transformations shared by core and GUI code; no Qt imports.
"""

from __future__ import annotations

import html


def escape_untrusted(text: str) -> str:
    """Escape *text* for safe use in HTML content or attribute values."""
    return html.escape(text, quote=True)


def literal_tooltip(text: str) -> str:
    """Return *text* as literal rich text for a tooltip; empty text stays empty."""
    if not text:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    body = escape_untrusted(normalized).replace("\n", "<br/>")
    return f'<qt><span style="white-space:pre-wrap;">{body}</span></qt>'


def literal_text(text: str) -> str:
    """Return *text* so a tooltip or a static message box shows it as written.

    Most text comes back unchanged. Only text with characters that are special
    in rich text is wrapped by :func:`literal_tooltip`.
    """
    return literal_tooltip(text) if "<" in text or "&" in text else text


__all__ = ["escape_untrusted", "literal_text", "literal_tooltip"]
