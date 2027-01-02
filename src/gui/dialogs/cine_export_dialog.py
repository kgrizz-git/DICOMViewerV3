"""
Cine export options dialog — format, quality, FPS, loop range, overlays.

Used before **File → Export Cine As…** chooses an output path. Window uses
``WindowStaysOnTopHint`` only while opening so the dialog is visible; it does
not stay on top after defocus (same pattern as other export dialogs).

Inputs:
    - Default FPS, total frame count, optional cine loop bounds.

Outputs:
    - :class:`CineExportOptions` when the user accepts.

Requirements:
    - PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from gui.cine_video_export import (
    CINE_VIDEO_QUALITY,
    CINE_VIDEO_QUALITY_CHOICES,
    resolve_ffmpeg_exe,
)

_FFMPEG_VIDEO_FORMATS = ("AVI", "MP4", "MPG")


@dataclass
class CineExportOptions:
    """User-selected options for cine video export."""

    video_format: str  # "GIF", "AVI", "MP4", or "MPG"
    fps: float
    use_cine_loop_bounds: bool
    loop_start_frame: int
    loop_end_frame: int
    include_overlays: bool
    export_scale: float  # 1.0, 1.5, 2.0, or 4.0 — same cap logic as PNG/JPG export
    video_quality: int = CINE_VIDEO_QUALITY  # imageio 1-10 scale; GIF ignores it


def _loop_bounds_available(
    loop_start: int | None,
    loop_end: int | None,
    total_frames: int,
) -> bool:
    """True when both A–B markers exist and the series has at least one frame."""
    return loop_start is not None and loop_end is not None and total_frames > 0


def _apply_loop_spin_values(
    loop_start_spin: QSpinBox,
    loop_end_spin: QSpinBox,
    *,
    has_bounds: bool,
    loop_start: int | None,
    loop_end: int | None,
    last_frame: int,
) -> None:
    """Fill the loop spin boxes, swapping a reversed A–B pair into order."""
    if not has_bounds:
        loop_start_spin.setValue(0)
        loop_end_spin.setValue(last_frame)
        return
    start = int(max(0, min(loop_start or 0, last_frame)))
    end = int(max(0, min(loop_end or last_frame, last_frame)))
    if end < start:
        start, end = end, start
    loop_start_spin.setValue(start)
    loop_end_spin.setValue(end)


def _notice_when_ffmpeg_missing(
    format_model: QStandardItemModel,
    format_combo: QComboBox,
) -> QLabel | None:
    """Disable AVI/MP4/MPG and return a notice when no FFmpeg executable resolves."""
    if resolve_ffmpeg_exe().source != "missing":
        return None
    for row, label in enumerate(("GIF", *_FFMPEG_VIDEO_FORMATS)):
        if label == "GIF":
            continue
        item = format_model.item(row)
        if item is None:
            continue
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
    if str(format_combo.currentText()).upper() in _FFMPEG_VIDEO_FORMATS:
        format_combo.setCurrentIndex(0)
    notice = QLabel(
        "FFmpeg was not found. Install ffmpeg on your PATH or set IMAGEIO_FFMPEG_EXE "
        "to the ffmpeg executable. GIF export remains available."
    )
    notice.setWordWrap(True)
    return notice


class CineExportDialog(QDialog):
    """Modal dialog for cine export settings."""

    def __init__(
        self,
        parent,
        *,
        default_fps: float,
        total_frames: int,
        loop_start: int | None,
        loop_end: int | None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export Cine As…")
        self.setModal(True)
        self.setWindowFlags(
            self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint
        )

        self._total = max(0, int(total_frames))
        last = max(0, self._total - 1)

        self._format_combo = QComboBox()
        format_model = QStandardItemModel()
        for label in ("GIF", "AVI", "MP4", "MPG"):
            format_model.appendRow(QStandardItem(label))
        self._format_combo.setModel(format_model)
        # Default **MP4**: Windows 11 Media Player documents in-box playback for .mp4 + MPEG-4;
        # .mpg is routed to MPEG-1/2 and usually needs the Store MPEG-2 Video Extension.
        self._format_combo.setCurrentIndex(2)
        self._format_combo.setToolTip(
            "**MP4** and **AVI**: MPEG-4 Part 2 (FFmpeg `mpeg4`), YUV 4:2:0 — best for Windows 11 "
            "Media Player without installing codecs. **MPG**: MPEG-2 program stream (needs the "
            "free **MPEG-2 Video Extension** from the Microsoft Store for typical WMP playback). "
            "**GIF**: animated GIF."
        )

        self._quality_combo = QComboBox()
        self._quality_combo.setAccessibleName("Quality")
        for label, quality in CINE_VIDEO_QUALITY_CHOICES:
            self._quality_combo.addItem(label, quality)
        self._quality_combo.setToolTip(
            "Applies to AVI, MP4, and MPG. Best keeps fine image noise but can make "
            "much larger files. Balanced and Smaller file smooth it away. GIF does "
            "not use this setting."
        )
        self._mpg_notice = QLabel(
            "MPG (MPEG-2) can stutter in some players for large or noisy frames. "
            "<b>MP4</b> is more compatible; choose MPG only when you need it."
        )
        self._mpg_notice.setObjectName("cineMpgNotice")
        self._mpg_notice.setWordWrap(True)
        self._mpg_notice.setStyleSheet(
            "QLabel { color: #b45309; padding: 6px; background: #fffbeb; }"
        )

        self._format_combo.currentTextChanged.connect(self._sync_quality_enabled)
        self._format_combo.currentTextChanged.connect(self._sync_mpg_notice)
        self._sync_quality_enabled(self._format_combo.currentText())
        self._sync_mpg_notice(self._format_combo.currentText())

        self._resolution_combo = QComboBox()
        res_model = QStandardItemModel()
        for label, scale in [("Native resolution", 1.0), ("1.5×", 1.5), ("2×", 2.0), ("4×", 4.0)]:
            item = QStandardItem(label)
            item.setData(scale, Qt.ItemDataRole.UserRole)
            res_model.appendRow(item)
        self._resolution_combo.setModel(res_model)
        self._resolution_combo.setCurrentIndex(0)
        res_tip = (
            "Same magnification options as **Export Images** (PNG/JPG). "
            "Frames taller/wider than 8192 px after scaling are stepped down automatically."
        )
        self._resolution_combo.setToolTip(res_tip)

        self._fps_spin = QDoubleSpinBox()
        self._fps_spin.setRange(0.1, 120.0)
        self._fps_spin.setDecimals(2)
        self._fps_spin.setSingleStep(0.5)
        self._fps_spin.setValue(float(max(0.1, default_fps)))

        self._use_loop_check = QCheckBox("Use cine loop range (A–B markers)")
        has_bounds = _loop_bounds_available(loop_start, loop_end, self._total)
        self._use_loop_check.setChecked(bool(has_bounds))
        self._use_loop_check.setEnabled(self._total > 1)

        self._loop_start = QSpinBox()
        self._loop_start.setRange(0, max(0, last))
        self._loop_end = QSpinBox()
        self._loop_end.setRange(0, max(0, last))
        _apply_loop_spin_values(
            self._loop_start,
            self._loop_end,
            has_bounds=has_bounds,
            loop_start=loop_start,
            loop_end=loop_end,
            last_frame=last,
        )

        loop_row = QFormLayout()
        loop_row.addRow("Loop start frame:", self._loop_start)
        loop_row.addRow("Loop end frame:", self._loop_end)

        loop_group = QGroupBox("Frame range")
        lg = QVBoxLayout()
        lg.addWidget(self._use_loop_check)
        lg.addLayout(loop_row)
        loop_group.setLayout(lg)

        self._overlay_check = QCheckBox("Include overlays, ROIs, and measurements")
        self._overlay_check.setChecked(False)
        self._overlay_check.setToolTip(
            "When enabled, export runs on the UI thread so annotation managers "
            "stay thread-safe. Large series may take longer."
        )

        help_lbl = QLabel(
            "Frames are rendered with the same LUT, rescale, resolution, and overlay drawing "
            "path as PNG/JPG export (not a viewport grab). Cancel removes a partial output file.\n"
            "GIF export does not require FFmpeg. AVI, MP4, and MPG use an external FFmpeg "
            "executable (the app bundle's LGPL ffmpeg when frozen, ffmpeg on PATH, or "
            "IMAGEIO_FFMPEG_EXE)."
        )
        help_lbl.setWordWrap(True)

        ffmpeg_notice = _notice_when_ffmpeg_missing(format_model, self._format_combo)

        privacy_notice = QLabel(
            "<b>Privacy notice:</b> Cine export can include visible image text, overlays, ROIs, "
            "and measurements. Review the rendered frames before sharing."
        )
        privacy_notice.setObjectName("cinePrivacyNotice")
        privacy_notice.setWordWrap(True)
        privacy_notice.setStyleSheet(
            "QLabel { color: #b45309; padding: 6px; background: #fffbeb; }"
        )

        res_group = QGroupBox("Resolution (same as image export)")
        res_layout = QVBoxLayout()
        res_layout.addWidget(self._resolution_combo)
        res_group.setLayout(res_layout)

        form = QFormLayout()
        form.addRow("Format:", self._format_combo)
        form.addRow("Quality:", self._quality_combo)
        form.addRow("Frames per second:", self._fps_spin)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout()
        root.addLayout(form)
        root.addWidget(res_group)
        root.addWidget(loop_group)
        root.addWidget(self._overlay_check)
        root.addWidget(help_lbl)
        root.addWidget(self._mpg_notice)
        if ffmpeg_notice is not None:
            root.addWidget(ffmpeg_notice)
        root.addWidget(privacy_notice)
        root.addWidget(buttons)
        self.setLayout(root)

    def _sync_quality_enabled(self, video_format: str) -> None:
        """Quality applies only to the FFmpeg formats, so disable it for GIF."""
        self._quality_combo.setEnabled(video_format.upper() in _FFMPEG_VIDEO_FORMATS)

    def _sync_mpg_notice(self, video_format: str) -> None:
        """Warn about MPEG-2 playback limits only when MPG is selected."""
        self._mpg_notice.setVisible(video_format.upper() == "MPG")

    def build_options(self) -> CineExportOptions:
        scale_data = self._resolution_combo.currentData()
        export_scale = float(scale_data) if scale_data is not None else 1.0
        return CineExportOptions(
            video_format=str(self._format_combo.currentText()).upper(),
            fps=float(self._fps_spin.value()),
            use_cine_loop_bounds=bool(self._use_loop_check.isChecked()),
            loop_start_frame=int(self._loop_start.value()),
            loop_end_frame=int(self._loop_end.value()),
            include_overlays=bool(self._overlay_check.isChecked()),
            export_scale=export_scale,
            video_quality=int(self._quality_combo.currentData()),
        )
