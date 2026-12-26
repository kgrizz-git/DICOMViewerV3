"""
Volume Render Dialog

Non-modal, resizable top-level window that hosts a ``VolumeViewerWidget``
for 3D volume rendering of a DICOM series.  Builds the ``MprVolume`` in a
background ``QThread`` (following the ``MprBuilderWorker`` pattern) and
shows a progress indicator during construction.

Note: This is intentionally a top-level ``QDialog`` (no *parent*) because
``QVTKRenderWindowInteractor`` creates a native child window that requires
its host to be a top-level widget on Windows.  Passing a parent would
trigger "QWidgetWindow must be a top level window" warnings and a blank
viewport.

Inputs:
    - ``List[pydicom.Dataset]`` — the series to render.
    - ``series_description`` — human-readable title string.

Outputs:
    - Interactive 3D volume rendering window.

Requirements:
    - PySide6
    - VTK (floor in requirements.in)
    - SimpleITK (for MprVolume)
"""

from __future__ import annotations

import logging
from typing import Any

from pydicom.dataset import Dataset
from PySide6.QtCore import QByteArray, QRect, QSize, Qt, QThread, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

_SETTINGS_GEOMETRY_KEY = "volume_render_dialog/geometry"
_INITIAL_DIALOG_SCREEN_WIDTH_FRACTION = 0.50
_INITIAL_DIALOG_MIN_SIDE = 480
_INITIAL_DIALOG_MAX_SIDE = 1440

from core.derived_dicom_io import source_instance_refs
from gui.volume.image_export import save_from_viewer
from gui.window_stacking import AppScopedStayOnTop, platform_supports_stay_on_top
from utils.debug_flags import DEBUG_VOLUME_3D

_log = logging.getLogger(__name__)


def _initial_dialog_size_for_screen(available_geometry: QRect | None) -> QSize:
    """Return a square first-launch size based on the selected screen's width."""
    if (
        available_geometry is None
        or available_geometry.width() <= 0
        or available_geometry.height() <= 0
    ):
        return QSize(800, 800)

    side = min(
        available_geometry.width(),
        available_geometry.height(),
        _INITIAL_DIALOG_MAX_SIDE,
        max(
            _INITIAL_DIALOG_MIN_SIDE,
            round(available_geometry.width() * _INITIAL_DIALOG_SCREEN_WIDTH_FRACTION),
        ),
    )
    return QSize(side, side)


def _initial_dialog_size() -> QSize:
    """Size a new top-level dialog for the screen under the pointer."""
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    return _initial_dialog_size_for_screen(
        screen.availableGeometry() if screen is not None else None
    )


# ---------------------------------------------------------------------------
# Background worker — builds MprVolume in a separate thread
# ---------------------------------------------------------------------------

class _VolumeBuilderWorker(QThread):
    """
    Background thread that builds an ``MprVolume`` from DICOM datasets and
    prepares volume data (numpy arrays + spatial metadata) for VTK.

    The expensive sitk-to-numpy conversion runs here so the main thread
    only needs to perform the fast VTK-attach step.

    Signals:
        build_finished (object): Emitted with ``VolumeData`` on success.  The
            temporary ``MprVolume`` is deliberately not retained after its
            float32 renderer input has been prepared, releasing its separate
            SimpleITK-backed source buffer before the VTK viewport opens.
            Named to avoid shadowing ``QThread.finished``.
        error (str): Emitted with a human-readable error message on failure.
    """

    build_finished = Signal(object)
    error = Signal(str)

    def __init__(self, datasets: list[Dataset]) -> None:
        super().__init__()
        self._datasets = datasets
        self._cancelled = False

    def cancel(self) -> None:
        """Request cancellation (checked between steps)."""
        self._cancelled = True

    def run(self) -> None:
        try:
            from core.mpr_volume import MprVolume
            from core.volume_renderer import VolumeRenderer

            if self._cancelled:
                return
            volume = MprVolume.from_datasets(self._datasets)
            if self._cancelled:
                return
            # Perform the expensive sitk -> numpy conversion on the
            # background thread so the main thread stays responsive.
            volume_data = VolumeRenderer.prepare_volume_data(
                volume.sitk_image,
                source_datasets=volume.source_datasets,
                apply_rescale=True,
            )
            if self._cancelled:
                return
            # No MPR consumer shares this short-lived volume-render build.
            # Emitting only VolumeData lets ``volume`` (and its sitk_image)
            # be released as soon as this worker returns.
            self.build_finished.emit(volume_data)
        except Exception:
            msg = "Failed to build 3D volume; details withheld"
            _log.error(msg)
            self.error.emit(msg)


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------

class VolumeRenderDialog(QDialog):
    """
    Non-modal top-level dialog for 3D volume rendering of a DICOM series.

    Created without a *parent* so the ``QVTKRenderWindowInteractor`` can
    host a native render window without "must be a top level window" errors
    on Windows.

    Usage::

        dlg = VolumeRenderDialog(datasets, "CT Chest")
        dlg.show()
    """

    def __init__(
        self,
        datasets: list[Dataset],
        series_description: str = "",
        parent: QWidget | None = None,
        config_manager: Any = None,
    ) -> None:
        # Intentionally do NOT pass parent to QDialog.  The VTK interactor
        # creates a native child window that requires its host to be a true
        # top-level widget.  We keep *parent* in the signature so the facade
        # call-site does not need to change.
        super().__init__(None)
        # Normal top-level window with minimize and maximize controls.
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self._datasets = datasets
        self._series_description = series_description
        self._config_manager = config_manager
        self._worker: _VolumeBuilderWorker | None = None
        self._viewer_widget: Any = None  # VolumeViewerWidget, set after build

        self.setWindowTitle(f"3D Volume Render \u2014 {series_description}" if series_description else "3D Volume Render")
        self.setMinimumSize(480, 360)
        # Non-modal.
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        # Restore remembered geometry if available; otherwise start square at
        # half the active screen's width.
        restored = False
        if self._config_manager is not None and hasattr(
            self._config_manager, "get"
        ):
            raw = self._config_manager.get(_SETTINGS_GEOMETRY_KEY)
            if raw:
                try:
                    self.restoreGeometry(QByteArray.fromBase64(raw.encode()))
                    restored = True
                except Exception:
                    pass
        if not restored:
            self.resize(_initial_dialog_size())

        # Not parent-based: the dialog is parentless, so this only watches the
        # application state and the window's own modal-block events.
        self._stay_on_top = AppScopedStayOnTop(self, enabled=self._keep_in_front_enabled)
        self._save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self._save_shortcut.activated.connect(self._on_save_image_shortcut)
        self._setup_ui()
        self._start_build()

    def _keep_in_front_enabled(self) -> bool:
        """Platform gate and the View > Keep 3D Viewer in Front setting."""
        if not platform_supports_stay_on_top():
            return False
        getter = getattr(self._config_manager, "get_keep_3d_viewer_in_front", None)
        return bool(getter()) if callable(getter) else True

    def refresh_stay_on_top(self) -> None:
        """Re-read the setting and update the native stay-on-top flag now."""
        self._stay_on_top.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        """Re-apply stay-on-top once the native window exists."""
        super().showEvent(event)
        helper = getattr(self, "_stay_on_top", None)  # absent on init-less test stubs
        if helper is not None:
            helper.on_shown()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build the initial layout with a progress indicator."""
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

        # Progress container (replaced after build).
        self._progress_container = QWidget(self)
        progress_layout = QVBoxLayout(self._progress_container)
        progress_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._progress_label = QLabel("Building 3D volume\u2026", self._progress_container)
        self._progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        progress_layout.addWidget(self._progress_label)

        self._progress_bar = QProgressBar(self._progress_container)
        self._progress_bar.setRange(0, 0)  # indeterminate
        self._progress_bar.setFixedWidth(300)
        progress_layout.addWidget(self._progress_bar)

        self._layout.addWidget(self._progress_container)

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _start_build(self) -> None:
        """Launch the background volume build."""
        self._worker = _VolumeBuilderWorker(self._datasets)
        self._worker.build_finished.connect(self._on_build_finished)
        self._worker.error.connect(self._on_build_error)
        self._worker.start()

    def _release_worker(self) -> None:
        """Safely tear down the build worker.

        The build_finished/error signals are emitted as the last action of
        ``run()`` and delivered to the main thread via a queued connection, so
        when these slots run the worker thread is finishing but may still be
        briefly alive at the C++ level.  We must ``wait()`` for it to fully
        terminate before dropping the last Python reference; otherwise the
        QThread is destroyed while still running ("QThread: Destroyed while
        thread is still running"), which aborts the process.
        """
        worker = self._worker
        if worker is not None:
            worker.wait()
        self._worker = None

    def _on_build_finished(self, volume_data: Any) -> None:
        """Handle successful volume construction.

        ``volume_data`` is a :class:`VolumeData` prepared on the background
        thread so that only the fast VTK-attach step runs here on the main
        thread.
        """
        self._release_worker()
        if DEBUG_VOLUME_3D:
            print(
                "[DEBUG-VOLUME-3D] Volume build finished — "
                f"array shape: {getattr(getattr(volume_data, 'array', None), 'shape', None)!r}"
            )

        # Remove progress indicator.
        if self._progress_container is not None:
            self._progress_container.setParent(None)
            self._progress_container.deleteLater()
        self._progress_container = None

        downsample_factor = max(
            1, int(getattr(volume_data, "downsample_factor", 1))
        )
        if downsample_factor > 1:
            downsample_notice = QLabel(
                "Large-volume protection: this 3D view was downsampled "
                f"{downsample_factor}× in each dimension to fit the available "
                "memory budget. Physical scale is preserved; fine detail may be reduced.",
                self,
            )
            downsample_notice.setStyleSheet(
                "background-color: #665500; color: #FFD700; padding: 6px; font-size: 12px;"
            )
            downsample_notice.setWordWrap(True)
            self._layout.addWidget(downsample_notice)

        # Show warning banner for non-spatial multiframe datasets.
        if self._datasets and hasattr(self._datasets[0], '_original_dataset'):
            from core.multiframe_handler import FrameType, classify_frame_type
            original = self._datasets[0]._original_dataset
            frame_type = classify_frame_type(original)
            if frame_type != FrameType.SPATIAL:
                warning_label = QLabel(
                    f"Warning: These frames appear to be {frame_type.value} rather than "
                    "spatial slices. The 3D reconstruction may not be anatomically meaningful.",
                    self,
                )
                warning_label.setStyleSheet(
                    "background-color: #665500; color: #FFD700; padding: 6px; font-size: 12px;"
                )
                warning_label.setWordWrap(True)
                self._layout.addWidget(warning_label)

        # Determine the modality so the viewer can select the right default preset.
        modality: str = ""
        if self._datasets:
            modality = str(getattr(self._datasets[0], "Modality", "") or "")

        try:
            from core.volume_renderer import VolumeRenderer
            from gui.volume_viewer_widget import VolumeViewerWidget

            renderer = VolumeRenderer()
            # Use attach_volume() with pre-computed data (numpy work already
            # done on the background thread by _VolumeBuilderWorker).
            renderer.attach_volume(volume_data)
            if DEBUG_VOLUME_3D:
                print(f"[DEBUG-VOLUME-3D] VolumeRenderer.attach_volume() complete.  modality={modality!r}")

            self._viewer_widget = VolumeViewerWidget(
                renderer,
                parent=self,
                config_manager=self._config_manager,
            )
            self._viewer_widget._source_template = (
                self._datasets[0] if self._datasets else None
            )
            self._viewer_widget._source_refs = source_instance_refs(self._datasets)
            self._layout.addWidget(self._viewer_widget)
            if DEBUG_VOLUME_3D:
                print("[DEBUG-VOLUME-3D] VolumeViewerWidget added to layout, calling initialize().")
            self._viewer_widget.initialize(
                modality=modality,
                rescale_applied=bool(getattr(volume_data, "rescale_applied", False)),
            )
            if DEBUG_VOLUME_3D:
                print("[DEBUG-VOLUME-3D] VolumeViewerWidget.initialize() complete.")
        except Exception:
            _log.error("Failed to set up 3D renderer; details withheld")
            QMessageBox.critical(
                self,
                "3D Volume Render Error",
                "Failed to initialize 3D rendering. Details were withheld to protect private data.",
            )
            self.close()

    def _on_build_error(self, message: str) -> None:
        """Handle volume build failure."""
        self._release_worker()
        QMessageBox.critical(
            self,
            "3D Volume Render Error",
            f"Could not build 3D volume:\n\n{message}",
        )
        self.close()

    def can_save_image(self) -> bool:
        """True once the viewer exists and Save Image… is enabled."""
        button = getattr(self._viewer_widget, "_save_image_btn", None)
        return button is not None and button.isEnabled()

    def save_image(self) -> bool:
        """Save the 3D frame (Save Image… flow); ``False`` until the viewer has painted."""
        if self._viewer_widget is None:
            return False
        return bool(save_from_viewer(self._viewer_widget))

    def _on_save_image_shortcut(self) -> None:
        """Ctrl+S: save the 3D frame once the viewer exists and has painted."""
        if self._viewer_widget is not None:
            save_from_viewer(self._viewer_widget)

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def closeEvent(self, event: Any) -> None:
        """Cancel any running worker, save geometry, and clean up VTK resources."""
        if DEBUG_VOLUME_3D:
            import traceback as _tb
            print("[DEBUG-VOLUME-3D] VolumeRenderDialog.closeEvent() fired!")
            _tb.print_stack()
        # Persist dialog geometry so the next open restores size + position.
        if self._config_manager is not None and hasattr(
            self._config_manager, "set"
        ):
            try:
                geo_b64 = bytes(self.saveGeometry().toBase64().data()).decode()
                self._config_manager.set(_SETTINGS_GEOMETRY_KEY, geo_b64)
            except Exception:
                pass
        if self._worker is not None:
            self._worker.cancel()
            self._worker.quit()
            self._worker.wait(3000)
            self._worker = None
        if self._viewer_widget is not None:
            self._viewer_widget.cleanup()
            self._viewer_widget = None
        super().closeEvent(event)
