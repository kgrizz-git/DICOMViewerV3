"""Close a ``QProgressDialog`` without it reporting a cancel.

``QProgressDialog`` emits ``canceled`` from its close event, so closing one
when work *finishes* runs whatever is connected to ``canceled``. That turned
every completed MPR build into a cancelled one, and makes QA flows report
"cancelled" after a successful run. Close finished-work dialogs with
:func:`close_progress_dialog`; a real Cancel click still emits ``canceled``.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSignalBlocker


def close_progress_dialog(dialog: Any) -> None:
    """Close *dialog* with its signals blocked, so ``canceled`` is not emitted.

    Accepts ``None`` and test doubles; only Qt objects are signal-blocked.
    """
    if dialog is None:
        return
    try:
        blocker = QSignalBlocker(dialog)
    except TypeError:  # not a QObject (e.g. a test double)
        dialog.close()
        return
    try:
        dialog.close()
    finally:
        blocker.unblock()
