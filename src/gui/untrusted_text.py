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

from typing import Any

from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import QTextBrowser, QWidget

from utils.untrusted_text import escape_untrusted, literal_text, literal_tooltip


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
