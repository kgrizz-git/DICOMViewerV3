"""End-to-end smoke of core features against the real app, from source.

Runs the same ``frozen_app_smoke.run_smoke`` that ``build.yml`` runs inside every
built app: open a folder (decoder fixtures plus a synthetic CT), export ROI
statistics, then the scenarios in ``app_smoke_scenarios``: toolbar icons, help
pages, slice navigation, window/level, PNG export, MPR build and cine MP4.
A feature broken in code fails here on every PR; one broken only by packaging
fails the build smoke.
"""

from __future__ import annotations

from pathlib import Path

from main_test_helpers import viewer_app

from app_smoke_scenarios import SCENARIOS
from frozen_app_smoke import run_smoke

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dicom_decoder"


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
