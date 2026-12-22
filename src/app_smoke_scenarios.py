"""Core-feature scenarios for the application smoke (source runs and frozen builds).

``frozen_app_smoke.run_smoke`` opens a folder holding the decoder fixtures plus a
synthetic CT series written here, then runs each scenario against the live app.
The same code runs from source in pytest (``tests/test_app_functional_smoke.py``)
and inside every built app (``scripts/check_frozen_app.py``), so a feature that
breaks in either place fails a check instead of reaching a user.

Each scenario returns ``True`` on success; unexpected exceptions are caught per
scenario and recorded as fixed codes, while a ``False`` result marks that
scenario failed in the report. All data is synthetic. Nothing here reads user
files or prints DICOM values or paths.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

SYNTHETIC_CT_SLICES = 12
SYNTHETIC_CT_SIZE = 32
SYNTHETIC_SERIES_NUMBER = 9000
BUILD_TIMEOUT_SECONDS = 120.0


def write_synthetic_ct(folder: Path) -> int:
    """Write a small axial CT series (one study, one series) and return its slice count."""
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

    study, series, frame = generate_uid(), generate_uid(), generate_uid()
    yy, xx = np.mgrid[0:SYNTHETIC_CT_SIZE, 0:SYNTHETIC_CT_SIZE]
    for index in range(SYNTHETIC_CT_SLICES):
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = CTImageStorage
        meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds = FileDataset("", {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID = CTImageStorage
        ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
        ds.StudyInstanceUID, ds.SeriesInstanceUID = study, series
        ds.FrameOfReferenceUID = frame
        ds.Modality = "CT"
        ds.PatientName = "Synthetic^Smoke"
        ds.PatientID = "SYNTHETIC"
        ds.SeriesNumber = SYNTHETIC_SERIES_NUMBER
        ds.InstanceNumber = index + 1
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.ImagePositionPatient = [0.0, 0.0, 2.0 * index]
        ds.SliceLocation = 2.0 * index
        ds.PixelSpacing = [1.0, 1.0]
        ds.SliceThickness = 2.0
        ds.Rows = ds.Columns = SYNTHETIC_CT_SIZE
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.BitsAllocated = ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 1
        ds.RescaleIntercept, ds.RescaleSlope = -1024, 1
        ds.WindowCenter, ds.WindowWidth = 40, 400
        pixels = (xx * 40 + yy * 20 + index * 50).astype(np.int16)
        ds.PixelData = pixels.tobytes()
        ds.is_little_endian, ds.is_implicit_VR = True, False
        ds.save_as(str(folder / f"synthetic_ct_{index:03d}.dcm"), write_like_original=False)
    return SYNTHETIC_CT_SLICES


class ScenarioContext:
    """Shared state for one smoke run."""

    def __init__(self, app: Any, workdir: Path, record: Callable[[str], None]) -> None:
        self.app = app
        self.workdir = workdir
        self.record = record

    def pump_until(self, done: Callable[[], bool], timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.app.processEvents()
            if done():
                return True
            time.sleep(0.01)
        return False

    def pane(self) -> tuple[int, dict[str, Any], dict[str, Any]]:
        index = self.app.focused_subwindow_index
        return index, self.app.subwindow_data[index], self.app.subwindow_managers[index]

    def synthetic_ct(self) -> tuple[str, str, list[Any]] | None:
        for study_uid, group in (self.app.current_studies or {}).items():
            for series_key, datasets in group.items():
                first = datasets[0] if datasets else None
                if getattr(first, "SeriesNumber", None) == SYNTHETIC_SERIES_NUMBER:
                    return study_uid, series_key, datasets
        return None

    def pixmap_signature(self) -> bytes:
        from PySide6.QtGui import QImage

        item = self.app.image_viewer.image_item
        if item is None:
            return b""
        image = item.pixmap().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        return bytes(image.constBits())


def _show_synthetic_ct(ctx: ScenarioContext) -> bool:
    found = ctx.synthetic_ct()
    if found is None:
        ctx.record("SYNTHETIC_CT_NOT_LOADED")
        return False
    _study, series_key, _datasets = found
    ctx.app._on_series_navigator_selected(series_key)
    return ctx.pump_until(
        lambda: ctx.pane()[1].get("current_series_uid") == series_key, 10.0
    )


def scenario_slice_navigation(ctx: ScenarioContext) -> bool:
    """Step to the next slice of the CT and check the image changes."""
    if not _show_synthetic_ct(ctx):
        return False
    before = (ctx.app.slice_navigator.get_current_slice(), ctx.pixmap_signature())
    ctx.app.slice_navigator.next_slice()
    ctx.pump_until(lambda: ctx.pixmap_signature() != before[1], 5.0)
    moved = ctx.app.slice_navigator.get_current_slice() == before[0] + 1
    return moved and ctx.pixmap_signature() != before[1]


def scenario_window_level(ctx: ScenarioContext) -> bool:
    """Apply a new window/level and check the displayed image changes."""
    _index, _data, managers = ctx.pane()
    before = ctx.pixmap_signature()
    managers["view_state_manager"].handle_window_changed(300.0, 1500.0)
    return ctx.pump_until(lambda: ctx.pixmap_signature() != before, 5.0)


def scenario_png_export(ctx: ScenarioContext) -> bool:
    """Export the current CT slice as PNG and check a non-empty image is written."""
    from PySide6.QtGui import QImage

    from gui.export_manager import ExportManager, ExportSliceRequest

    found = ctx.synthetic_ct()
    if found is None:
        return False
    target = ctx.workdir / "slice.png"
    ok, _ = ExportManager().export_slice(
        ExportSliceRequest(found[2][0], str(target), "PNG")
    )
    return bool(ok) and target.is_file() and not QImage(str(target)).isNull()


def scenario_mpr(ctx: ScenarioContext) -> bool:
    """Build a coronal MPR of the CT and check it is installed in the pane."""
    from core.mpr_builder import MprBuilder
    from gui.dialogs.mpr_dialog import MprRequest

    found = ctx.synthetic_ct()
    if found is None:
        return False
    _study, series_key, datasets = found
    index = ctx.app.focused_subwindow_index
    request = MprRequest(
        series_key=series_key,
        datasets=list(datasets),
        output_plane=MprBuilder.standard_planes()["coronal"],
        output_spacing_mm=1.0,
        output_thickness_mm=1.0,
        interpolation="linear",
        combine_mode="none",
        slab_thickness_mm=0.0,
        orientation_label="Coronal",
    )
    ctx.app._mpr_controller._on_mpr_requested(index, request)
    built = ctx.pump_until(
        lambda: ctx.app.subwindow_data[index].get("mpr_result") is not None,
        BUILD_TIMEOUT_SECONDS,
    )
    if not built:
        ctx.record("MPR_NOT_ACTIVATED")
    return built


def scenario_cine_mp4(ctx: ScenarioContext) -> bool:
    """Encode a short MP4 through the bundled FFmpeg."""
    from PySide6.QtGui import QColor, QImage

    from gui.dialogs.cine_export_encode_thread import CineVideoEncodeThread

    frames = []
    for index in range(6):
        image = QImage(64, 64, QImage.Format.Format_RGB888)
        image.fill(QColor(index * 40, 80, 160))
        path = ctx.workdir / f"frame_{index:02d}.png"
        image.save(str(path))
        frames.append(path)
    target = ctx.workdir / "cine.mp4"
    outcome: list[bool] = []
    cancel_event = threading.Event()
    thread = CineVideoEncodeThread(
        frames, str(target), "MP4", 5.0, cancel_event
    )
    thread.succeeded.connect(lambda: outcome.append(True))
    thread.failed.connect(lambda _msg: outcome.append(False))
    thread.start()
    finished = ctx.pump_until(
        lambda: bool(outcome) and thread.isFinished(), BUILD_TIMEOUT_SECONDS
    )
    if not finished:
        finished = ctx.pump_until(
            lambda: bool(outcome) and thread.isFinished(), 5.0
        )
    if not finished:
        cancel_event.set()
        if not thread.wait(5000):
            thread.terminate()
            thread.wait()  # never release the temp frames while the worker runs
        ctx.record("CINE_MP4_TIMEOUT")
        return False
    thread.wait(5000)
    return outcome == [True] and target.is_file() and target.stat().st_size > 0


def scenario_toolbar_icons(ctx: ScenarioContext) -> bool:
    """Every icon-bearing toolbar action must have loaded its icon."""
    from PySide6.QtWidgets import QToolBar

    actions = [
        action
        for toolbar in ctx.app.main_window.findChildren(QToolBar)
        for action in toolbar.actions()
        if not action.isSeparator() and action.text()
    ]
    missing = [action for action in actions if action.icon().isNull()]
    return len(actions) >= 10 and not missing


def scenario_help_pages(_ctx: ScenarioContext) -> bool:
    """The help dialogs' templates resolve to real files."""
    from gui.dialogs import fusion_technical_doc_dialog, quick_start_guide_dialog

    return (
        (quick_start_guide_dialog.HELP_DIR / "quick_start_guide.html").is_file()
        and (fusion_technical_doc_dialog.HELP_DIR / "fusion_technical_doc.html").is_file()
    )


def scenario_study_index(ctx: ScenarioContext) -> bool:
    """Add the CT folder to a throwaway encrypted index, find it, and check encryption.

    Uses a fixed test passphrase, never the real key, so it does not touch the
    OS credential store. On Windows and macOS it also checks that a real
    credential-store backend was bundled (resolving it reads no secrets).
    """
    import sys

    from core.study_index.index_folder_thread import StudyIndexFolderThread
    from core.study_index.sqlcipher_store import (
        StudyIndexStore,
        is_plain_sqlite_readable,
    )

    found = ctx.synthetic_ct()
    if found is None:
        ctx.record("STUDY_INDEX_NO_SYNTHETIC_CT")
        return False
    study_uid = found[0]
    db_path = str(ctx.workdir / "smoke_index.sqlite")
    passphrase = "synthetic-smoke-passphrase"
    added: list[int] = []
    thread = StudyIndexFolderThread(
        root_dir=str(ctx.workdir / "input"),
        db_path=db_path,
        passphrase=passphrase,
        should_cancel=lambda: False,
    )
    thread.finished_ok.connect(added.append)
    thread.run()  # synchronous; the worker is what is under test
    if not added or added[0] < SYNTHETIC_CT_SLICES:
        ctx.record("STUDY_INDEX_NOTHING_ADDED")
        return False
    rows = StudyIndexStore(db_path, passphrase).search(modality="CT")
    if not any(row.get("study_uid") == study_uid for row in rows):
        ctx.record("STUDY_INDEX_NOT_FOUND")
        return False
    if is_plain_sqlite_readable(db_path):
        ctx.record("STUDY_INDEX_NOT_ENCRYPTED")
        return False
    if sys.platform in ("win32", "darwin"):
        import keyring

        backend_module = type(keyring.get_keyring()).__module__
        if backend_module.startswith(("keyring.backends.fail", "keyring.backends.null")):
            ctx.record("STUDY_INDEX_NO_CREDENTIAL_STORE")
            return False
    return True


# Order matters: navigation and window/level run on the CT before MPR replaces it.
SCENARIOS: dict[str, Callable[[ScenarioContext], bool]] = {
    "toolbar_icons": scenario_toolbar_icons,
    "help_pages": scenario_help_pages,
    "slice_navigation": scenario_slice_navigation,
    "window_level": scenario_window_level,
    "png_export": scenario_png_export,
    "mpr": scenario_mpr,
    "cine_mp4": scenario_cine_mp4,
    "study_index": scenario_study_index,
}


def run_scenarios(ctx: ScenarioContext) -> dict[str, bool]:
    """Run every scenario; an exception fails that scenario only."""
    results: dict[str, bool] = {}
    for name, scenario in SCENARIOS.items():
        try:
            results[name] = bool(scenario(ctx))
        except Exception as error:  # recorded as a fixed code, never re-raised
            ctx.record(f"SCENARIO_EXCEPTION:{name}:{type(error).__name__}")
            results[name] = False
    return results
