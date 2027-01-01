"""Tests for ``gui.mpr_dicom_save_flow`` message rendering."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtGui import QTextDocument

import gui.mpr_dicom_save_flow as save_flow


@pytest.mark.qt
def test_save_success_message_shows_export_path_literally(qapp, monkeypatch) -> None:
    """Paths with rich-text-like characters appear literally in the success dialog."""
    path = r"C:\scans\<b>bold</b> & co\out.dcm"
    result = SimpleNamespace(n_slices=1)
    monkeypatch.setattr(
        save_flow,
        "write_mpr_series",
        MagicMock(return_value=[path]),
    )
    monkeypatch.setattr(save_flow.copy, "deepcopy", lambda dataset: dataset)

    with patch.object(save_flow.QMessageBox, "information") as information:
        save_flow._save_mpr_write_series(None, "/out", result, object(), object())

    information.assert_called_once()
    rendered = QTextDocument()
    rendered.setHtml(information.call_args.args[2])
    assert path in rendered.toPlainText()
