"""
Helpers for displaying untrusted text as literal characters in Qt widgets.

**Inputs:** text strings that may contain characters with special meaning in
rich text or HTML.

**Outputs:** escaped HTML for controlled rich-text fragments, literal
rich-text tooltip and message strings, and a ``QTextBrowser`` subclass that does not
load external resources.

**Requirements:** PySide6 and the standard library ``html`` module.
"""

from __future__ import annotations

import html
from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import QTextBrowser, QWidget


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


class LiteralTextBrowser(QTextBrowser):
    """Rich-text browser that shows markup literally and loads no resources."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)

    def loadResource(self, type: int, name: QUrl | str, /) -> Any:
        """Return an empty resource for every request without reading from disk."""
        if type == QTextDocument.ResourceType.ImageResource.value:
            return QImage()
        return ""


__all__ = ["LiteralTextBrowser", "escape_untrusted", "literal_text", "literal_tooltip"]
