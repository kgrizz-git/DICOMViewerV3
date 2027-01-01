"""Tests for literal display of DICOM text in Qt rich-text widgets."""

from __future__ import annotations

import pytest
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence as DicomSequence
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QImage, QTextDocument
from PySide6.QtWidgets import QLabel, QTextBrowser

from gui.dialogs.about_this_file_dialog import AboutThisFileDialog
from gui.dialogs.mpr_dialog import MprDialog
from gui.dialogs.structured_report_browser_dialog import StructuredReportBrowserDialog
from gui.series_navigator_view import StudyLabel
from gui.untrusted_text import (
    LiteralTextBrowser,
    escape_untrusted,
    literal_text,
    literal_tooltip,
)

SAMPLE_TEXT = r'<img src="\\sr-html-escape-test\share\x"><b>spoof</b>'


def _code(meaning: str) -> Dataset:
    item = Dataset()
    # Keep the literal string intact for LO values containing backslashes.
    object.__setattr__(item, "CodeMeaning", meaning)
    return item


def _item(value_type: str, **attrs: object) -> Dataset:
    item = Dataset()
    item.ValueType = value_type
    for name, value in attrs.items():
        setattr(item, name, value)
    return item


def _dataset(*items: Dataset) -> Dataset:
    ds = Dataset()
    ds.SOPClassUID = "1.2.840.10008.5.1.4.1.1.88.11"
    ds.Modality = "SR"
    ds.SeriesDescription = "Synthetic SR"
    ds.ContentSequence = DicomSequence(list(items))
    return ds


def _dialog(ds: Dataset, *, privacy: bool = False) -> StructuredReportBrowserDialog:
    return StructuredReportBrowserDialog(
        None,
        ds,
        get_privacy_enabled=lambda: privacy,
    )


def _select_first_node(dlg: StructuredReportBrowserDialog) -> None:
    idx = dlg._model.index(0, 0)
    assert idx.isValid()
    dlg._tree_view.setCurrentIndex(idx)


def test_escape_untrusted_escapes_markup_characters() -> None:
    assert escape_untrusted('<b a="x">&\'</b>') == "&lt;b a=&quot;x&quot;&gt;&amp;&#x27;&lt;/b&gt;"


def test_literal_tooltip_escapes_and_preserves_lines() -> None:
    assert literal_tooltip("") == ""
    wrapped = literal_tooltip(f"Line 1\r\n{SAMPLE_TEXT}\rLine 3\n<b>x</b>")
    assert wrapped.startswith("<qt>")
    assert wrapped.endswith("</qt>")
    assert "<br/>" in wrapped
    assert "\r" not in wrapped
    assert "&lt;img" in wrapped
    assert "&lt;b&gt;" in wrapped
    assert "<img" not in wrapped


@pytest.mark.qt
def test_literal_tooltip_preserves_consecutive_spaces(qapp) -> None:
    wrapped = literal_tooltip("/data/A  B/x.dcm")
    document = QTextDocument()
    document.setHtml(wrapped)
    assert document.toPlainText() == "/data/A  B/x.dcm"


@pytest.mark.qt
def test_detail_pane_shows_literal_markup_and_keeps_bold_labels(qapp) -> None:
    ds = _dataset(
        _item(
            "TEXT",
            ConceptNameCodeSequence=DicomSequence([_code(SAMPLE_TEXT)]),
            TextValue=SAMPLE_TEXT,
        )
    )
    dlg = _dialog(ds)
    try:
        _select_first_node(dlg)
        detail = dlg._detail
        assert isinstance(detail, LiteralTextBrowser)
        assert detail.openLinks() is False
        assert detail.openExternalLinks() is False

        plain = detail.toPlainText()
        assert "Concept:" in plain
        assert "<img" in plain
        assert "<b>spoof</b>" in plain
        assert SAMPLE_TEXT in plain

        html = detail.toHtml()
        assert "&lt;img" in html
        assert "&lt;b&gt;" in html
        assert "<img" not in html
        assert "font-weight:700" in html
        assert "Concept" in html
    finally:
        dlg.close()


@pytest.mark.qt
def test_literal_text_browser_does_not_read_resource_file(qapp, tmp_path, monkeypatch) -> None:
    image_path = tmp_path / "sample.png"
    image = QImage(1, 1, QImage.Format.Format_RGB32)
    image.fill(QColor(255, 0, 0))
    assert image.save(str(image_path))

    def _fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("default loadResource was called")

    monkeypatch.setattr(QTextBrowser, "loadResource", _fail)
    url = QUrl.fromLocalFile(str(image_path)).toString()
    browser = LiteralTextBrowser()
    try:
        browser.setHtml(f'<img src="{url}">')
        resource_type = QTextDocument.ResourceType.ImageResource.value
        resource = browser.document().resource(resource_type, QUrl(url))
        assert isinstance(resource, QImage)
        assert resource.isNull()
    finally:
        browser.close()


@pytest.mark.qt
def test_privacy_masks_text_value_only_and_keeps_other_text_literal(qapp) -> None:
    ds = _dataset(
        _item(
            "TEXT",
            ConceptNameCodeSequence=DicomSequence([_code("Finding")]),
            TextValue=SAMPLE_TEXT,
        )
    )
    dlg = _dialog(ds, privacy=True)
    try:
        _select_first_node(dlg)
        plain = dlg._detail.toPlainText()
        assert "[Redacted]" in plain
        assert "Finding" in plain
        assert "spoof" not in plain
        assert "<img" not in plain
    finally:
        dlg.close()


@pytest.mark.qt
def test_privacy_keeps_code_text_literal_and_escaped_in_html(qapp) -> None:
    ds = _dataset(
        _item(
            "CODE",
            ConceptNameCodeSequence=DicomSequence([_code(SAMPLE_TEXT)]),
            ConceptCodeSequence=DicomSequence([_code(SAMPLE_TEXT)]),
        )
    )
    dlg = _dialog(ds, privacy=True)
    try:
        _select_first_node(dlg)
        plain = dlg._detail.toPlainText()
        assert "<img" in plain
        assert "<b>spoof</b>" in plain
        html = dlg._detail.toHtml()
        assert "&lt;img" in html
        assert "<img" not in html
    finally:
        dlg.close()


@pytest.mark.qt
def test_tree_display_role_keeps_raw_text(qapp) -> None:
    ds = _dataset(
        _item(
            "TEXT",
            ConceptNameCodeSequence=DicomSequence([_code(SAMPLE_TEXT)]),
            TextValue=SAMPLE_TEXT,
        )
    )
    dlg = _dialog(ds)
    try:
        concept = dlg._model.data(dlg._model.index(0, 0), Qt.ItemDataRole.DisplayRole)
        value = dlg._model.data(dlg._model.index(0, 3), Qt.ItemDataRole.DisplayRole)
        assert SAMPLE_TEXT in str(concept)
        assert SAMPLE_TEXT in str(value)
        assert "&lt;" not in str(concept)
        assert "&lt;" not in str(value)
    finally:
        dlg.close()


@pytest.mark.qt
def test_tooltip_wrapper_used_by_navigator_widget(qapp) -> None:
    label = StudyLabel("Study A")
    text = f"Study description: {SAMPLE_TEXT}\nSeries description: Series"
    label.apply_navigator_tooltip(text)
    expected = literal_tooltip(text)
    assert expected.startswith("<qt>")
    assert "&lt;img" in expected
    assert label.toolTip() == expected
    assert label.label.toolTip() == expected
    label.apply_navigator_tooltip("")
    assert label.toolTip() == ""
    assert label.label.toolTip() == ""


@pytest.mark.qt
def test_file_info_value_labels_use_plain_text(qapp) -> None:
    ds = Dataset()
    object.__setattr__(ds, "StudyDescription", SAMPLE_TEXT)
    dlg = AboutThisFileDialog()
    try:
        dlg.update_file_info(ds, None)
        label = dlg.labels["study_description"]
        assert label.textFormat() == Qt.TextFormat.PlainText
        assert label.text() == SAMPLE_TEXT
        assert "&lt;" not in label.text()
    finally:
        dlg.close()


@pytest.mark.qt
def test_mpr_series_info_label_uses_plain_text(qapp, monkeypatch) -> None:
    monkeypatch.setattr("gui.dialogs.mpr_dialog.MprVolume.available", lambda datasets: True)
    ds = Dataset()
    ds.Rows = 4
    ds.Columns = 4
    ds.PixelSpacing = [1.0, 1.0]
    ds.SliceThickness = 1.0
    study_uid = '<img src="x">'
    loaded_series = {
        "series-a": {
            "description": "CT",
            "modality": "CT",
            "n_slices": 1,
            "study_uid": study_uid,
            "datasets": [ds],
        }
    }
    dlg = MprDialog(loaded_series)
    try:
        label = dlg._series_info_label
        assert label.textFormat() == Qt.TextFormat.PlainText
        assert study_uid in label.text()
        assert "&lt;" not in label.text()
    finally:
        dlg.close()


@pytest.mark.qt
def test_warning_and_fallback_labels_use_plain_text(qapp) -> None:
    dlg = _dialog(_dataset())
    try:
        labels = dlg.findChildren(QLabel)
        warning = [
            lbl for lbl in labels if lbl.text().startswith("Dataset has no ContentSequence")
        ]
        assert len(warning) == 1
        assert "No ContentSequence." in warning[0].text()
        assert warning[0].textFormat() == Qt.TextFormat.PlainText
        fallback = [
            lbl for lbl in labels if lbl.text() == "Not a dose SR or summary unavailable."
        ]
        assert len(fallback) == 1
        assert fallback[0].textFormat() == Qt.TextFormat.PlainText
    finally:
        dlg.close()


@pytest.mark.parametrize("text", ["", "Chest", "/data/study one/image.dcm", "a > b\nnext"])
def test_literal_text_keeps_ordinary_text_unchanged(text: str) -> None:
    assert literal_text(text) == text


@pytest.mark.parametrize("text", ["<b>Chest</b>", "&lt;b>Chest", "Head & Neck"])
def test_literal_text_shows_special_characters_as_written(text: str) -> None:
    shown = QTextDocument()
    shown.setHtml(literal_text(text))
    assert shown.toPlainText() == text
