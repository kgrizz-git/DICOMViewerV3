"""End-to-end smoke of core features against the real app, from source.

Runs the same ``frozen_app_smoke.run_smoke`` that ``build.yml`` runs inside every
built app: open a folder (decoder fixtures plus a synthetic CT), export ROI
statistics, then the scenarios in ``app_smoke_scenarios``: toolbar icons, help
pages, slice navigation, window/level, PNG export, MPR build, cine MP4, and the
encrypted study index. A feature broken in code fails here on every PR; one
broken only by packaging fails the build smoke.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from main_test_helpers import viewer_app
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QGraphicsPixmapItem

from app_smoke_scenarios import SCENARIOS, ScenarioContext
from frozen_app_smoke import run_smoke

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dicom_decoder"


def _image(color: QColor) -> QImage:
    image = QImage(2, 2, QImage.Format.Format_RGB888)
    image.fill(color)
    return image


@pytest.mark.qt
def test_pixmap_signature_compares_pixels_not_pixmap_objects(qapp) -> None:
    item = QGraphicsPixmapItem(QPixmap.fromImage(_image(QColor(10, 20, 30))))
    ctx = ScenarioContext(
        SimpleNamespace(image_viewer=SimpleNamespace(image_item=item)),
        Path("."),
        lambda _code: None,
    )
    first = ctx.pixmap_signature()
    item.setPixmap(QPixmap.fromImage(_image(QColor(10, 20, 30))))
    assert ctx.pixmap_signature() == first
    item.setPixmap(QPixmap.fromImage(_image(QColor(90, 20, 30))))
    assert ctx.pixmap_signature() != first


@pytest.mark.qt
def test_core_features_work_end_to_end(qapp, tmp_path: Path) -> None:
    with viewer_app(tmp_path) as app:
        config = app.config_manager.config
        config["study_index_auto_add_consent"] = False
        config["study_index_auto_add_on_open"] = False
        report = run_smoke(app, FIXTURES, streams_missing=False)

    assert report["failures"] == []
    assert report["opened"] is True
    assert report["exports"] == {"TXT": True, "CSV": True, "XLSX": True}
    assert report["scenarios"] == dict.fromkeys(SCENARIOS, True)
    assert report["passed"] is True
