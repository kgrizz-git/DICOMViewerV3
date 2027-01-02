"""
Cine video export — frame index math, per-frame rasterization, and imageio encoding.

Builds deterministic frame lists from cine loop bounds, renders each frame with the
same LUT / photometric / projection / overlay path as :class:`core.export_manager.ExportManager`
PNG export (no ``grab()``), then writes **GIF** / **AVI** / **MP4** / **MPG** via **imageio** +
**imageio-ffmpeg** (FFmpeg subprocess with **no** ``shell=True``).

**Codecs (Windows 11 Media Player):** **GIF** uses imageio’s Pillow-backed writer; per-frame
delay is **milliseconds** (:func:`gif_frame_duration_milliseconds`) per the Pillow plugin API.
**AVI** and **MP4** use **MPEG-4 Part 2** (``mpeg4``) with **YUV 4:2:0** — not motion-JPEG /
PNG-in-AVI (**MPNG**). **MP4** adds ``-movflags +faststart`` so metadata is front-loaded for
players that stream from disk. Microsoft documents in-the-box **Media Player** support for
``.mp4`` with **MPEG-4** video; **``.mpg`` is treated as MPEG-1/2** in that matrix and
typically needs the free **MPEG-2 Video Extension** from the Store, so **MPG** here uses
canonical **MPEG-2** in a program stream (FFmpeg ``mpeg2video``) for standards-minded
archives and apps that have the extension — use **MP4** or **AVI** on stock Windows 11 if
you need playback without installing that add-on. This module does **not** write **H.264**
(**libx264** / AVC) by default (patent and redistribution policy vary; see **AGENTS.md** /
**CHANGELOG**).

Inputs:
    - ``Dataset`` per frame, ``studies`` map, window/level, optional ROI/overlay managers.

Outputs:
    - Video files on disk; optional temporary PNG frames (caller cleans up).
    - When projection is enabled, a frame whose slab cannot be built yields no
      rasterized image (:func:`rasterize_cine_export_frame` returns ``None``);
      :func:`inform_cine_export_skip_summary` reports all-skipped vs partial skips.

Requirements:
    - Pillow, numpy, pydicom, **imageio**, **imageio-ffmpeg**; ``core.dicom_processor``,
      ``core.export_rendering``.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal, cast

import imageio.v2 as imageio
import numpy as np
from PIL import Image
from pydicom.dataset import Dataset
from PySide6.QtWidgets import QMessageBox

from core.dicom_processor import DICOMProcessor
from core.lut_display import grayscale_export_kwargs, invert_color_export_image
from gui import export_rendering as _er

_MSG_EXPORT_CANCELLED = "Export cancelled."
_MSG_FFMPEG_MISSING = (
    "FFmpeg was not found. Install ffmpeg on your PATH or set the "
    "IMAGEIO_FFMPEG_EXE environment variable to the ffmpeg executable."
)

# Quality for AVI, MP4, and MPG on imageio's 1-10 scale (10 is best; its default is 5).
# imageio-ffmpeg turns it into FFmpeg's ``-qscale:v``, where 1 is best and 31 is worst:
# 5 gives 16 (visible compression), 8 gives 6 (most fine image noise is lost), and 10
# gives 1. Files grow with quality. GIF does not use it.
CINE_VIDEO_QUALITY = 10

# **Export Cine** choices, best first. Each label maps to the scale above.
CINE_VIDEO_QUALITY_CHOICES: tuple[tuple[str, int], ...] = (
    ("Best", CINE_VIDEO_QUALITY),
    ("Balanced", 8),
    ("Smaller file", 5),
)

FfmpegSource = Literal["user_env", "bundled", "path", "dev_wheel", "missing"]


@dataclass(frozen=True)
class FfmpegResolution:
    """Result of :func:`resolve_ffmpeg_exe` — path and how it was discovered."""

    path: Path | None
    source: FfmpegSource


def _ffmpeg_bundled_exe_name() -> str:
    """Frozen-bundle filename under ``ffmpeg/`` (``ffmpeg.exe`` on Windows)."""
    if sys.platform.startswith("win"):
        return "ffmpeg.exe"
    return "ffmpeg"


def _dev_wheel_ffmpeg_path() -> Path | None:
    """
    Wheel-shipped FFmpeg binary in an unfrozen dev/venv install.

    Uses package resources only — does not call ``imageio_ffmpeg.get_ffmpeg_exe()``.
    """
    from imageio_ffmpeg._definitions import FNAME_PER_PLATFORM, get_platform

    plat = get_platform()
    fname = FNAME_PER_PLATFORM.get(plat, "")
    if not fname:
        return None
    # ``files()`` is typed as a Traversable. An installed wheel is a real path;
    # ``str()`` is what ``Path`` accepts, and a non-file result falls through.
    candidate = Path(str(files("imageio_ffmpeg.binaries") / fname))
    if candidate.is_file():
        return candidate
    return None


def resolve_ffmpeg_exe() -> FfmpegResolution:
    """
    Locate an FFmpeg executable for cine export without mutating ``os.environ``.

    Priority: ``IMAGEIO_FFMPEG_EXE`` (existing file) → frozen bundle → ``PATH`` →
    dev wheel (unfrozen only) → missing.
    """
    env_val = os.environ.get("IMAGEIO_FFMPEG_EXE", "")
    if env_val:
        env_path = Path(env_val)
        if env_path.is_file():
            return FfmpegResolution(path=env_path, source="user_env")

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled = Path(meipass) / "ffmpeg" / _ffmpeg_bundled_exe_name()
            if bundled.is_file():
                return FfmpegResolution(path=bundled, source="bundled")

    which_result = shutil.which("ffmpeg")
    if which_result:
        path_candidate = Path(which_result)
        if path_candidate.is_file():
            return FfmpegResolution(path=path_candidate, source="path")

    if not getattr(sys, "frozen", False):
        wheel_path = _dev_wheel_ffmpeg_path()
        if wheel_path is not None:
            return FfmpegResolution(path=wheel_path, source="dev_wheel")

    return FfmpegResolution(path=None, source="missing")


def clamp_int(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def build_cine_export_frame_indices(
    total_slices: int,
    loop_start_frame: int | None,
    loop_end_frame: int | None,
    use_cine_loop_bounds: bool,
) -> list[int]:
    """
    Return inclusive frame indices to export in order.

    If ``use_cine_loop_bounds`` is False, exports ``0 .. total_slices - 1``.
    If True, uses ``loop_start_frame`` / ``loop_end_frame`` (same semantics as
    :class:`gui.cine_player.CinePlayer`), clamped to the valid range.
    """
    if total_slices <= 0:
        return []
    last = total_slices - 1
    if not use_cine_loop_bounds:
        return list(range(total_slices))
    ls = int(loop_start_frame) if loop_start_frame is not None else 0
    le = int(loop_end_frame) if loop_end_frame is not None else last
    ls = clamp_int(ls, 0, last)
    le = clamp_int(le, 0, last)
    if le < ls:
        ls, le = le, ls
    return list(range(ls, le + 1))


def effective_fps_for_encoder(video_format: str, requested_fps: float) -> float:
    """Clamp FPS to a sane range for FFmpeg / GIF writers."""
    _ = video_format  # reserved for format-specific clamps
    fps = float(requested_fps)
    if fps <= 0:
        fps = 10.0
    return float(max(1.0, min(fps, 120.0)))


def gif_frame_duration_milliseconds(video_format: str, requested_fps: float) -> float:
    """
    Per-frame display duration (**milliseconds**) for GIF export.

    ImageIO routes GIF writes through the **Pillow** v3 plugin, whose ``duration`` argument
    is in **ms** (see imageio ``pillow.py`` — passing seconds is interpreted as sub‑1 ms
    delays and many viewers clamp all frames to the same minimum interval).

    Uses the same FPS clamp as :func:`effective_fps_for_encoder` so the dialog /
    :class:`CineVideoEncodeThread` FPS matches GIF metadata.
    """
    eff = effective_fps_for_encoder(video_format, requested_fps)
    return 1000.0 / max(eff, 1e-6)


def ffmpeg_codec_and_params_for_cine_container(video_format: str) -> tuple[str, list[str]]:
    """
    Return ``(codec, ffmpeg_params)`` for FFmpeg-backed cine containers.

    ``video_format`` is ``\"AVI\"``, ``\"MP4\"``, or ``\"MPG\"`` (case-insensitive).
    GIF is not handled here — callers use the dedicated GIF writer.

    Raises:
        ValueError: if the format is not AVI, MP4, or MPG.
    """
    fmt = str(video_format).strip().upper()
    if fmt == "AVI":
        # MPEG-4 Part 2 in AVI — broadly supported on Windows vs. PNG/MJPEG-in-AVI (MPNG).
        return ("mpeg4", ["-pix_fmt", "yuv420p"])
    if fmt == "MP4":
        # MPEG-4 Part 2 in MP4 — matches Windows 11 Media Player “MPEG-4” in-box path for .mp4.
        return ("mpeg4", ["-pix_fmt", "yuv420p", "-movflags", "+faststart"])
    if fmt == "MPG":
        # MPEG-2 in MPEG program stream — conventional .mpg. Windows 11 Media Player lists
        # .mpg under MPEG-1/2 and commonly requires the Store **MPEG-2 Video Extension**;
        # putting MPEG-4 video in .mpg still fails there, so prefer **MP4**/**AVI** for MPEG-4.
        return ("mpeg2video", ["-f", "mpeg", "-pix_fmt", "yuv420p"])
    raise ValueError(f"No FFmpeg codec mapping for format: {video_format!r}")


@dataclass
class CineFrameRequest:
    """Inputs for :func:`rasterize_cine_export_frame`."""

    dataset: Dataset
    studies: dict[str, dict[str, list[Dataset]]]
    study_uid: str
    series_uid: str
    slice_index: int
    total_slices: int
    window_level_option: str
    current_window_center: float | None
    current_window_width: float | None
    include_overlays: bool
    use_rescaled_values: bool
    roi_manager: Any
    overlay_manager: Any
    measurement_tool: Any
    config_manager: Any
    text_annotation_tool: Any
    arrow_annotation_tool: Any
    projection_enabled: bool
    projection_type: str
    projection_slice_count: int
    export_scale: float = 1.0
    scale_annotations_with_image: bool = False
    subwindow_annotation_managers: list[dict[str, Any]] | None = None
    image_inverted: bool = False
    lut: Any = None
    voi_from_dicom: bool = False


def rasterize_cine_export_frame(request: CineFrameRequest) -> Image.Image | None:
    """
    Rasterize one frame like PNG export (window/level, photometric, projection, overlays).

    Must be called from the **Qt main thread** when overlays reference live managers.
    """
    dataset = request.dataset
    studies = request.studies
    study_uid = request.study_uid
    series_uid = request.series_uid
    slice_index = request.slice_index
    total_slices = request.total_slices
    window_level_option = request.window_level_option
    current_window_center = request.current_window_center
    current_window_width = request.current_window_width
    include_overlays = request.include_overlays
    use_rescaled_values = request.use_rescaled_values
    roi_manager = request.roi_manager
    overlay_manager = request.overlay_manager
    measurement_tool = request.measurement_tool
    config_manager = request.config_manager
    text_annotation_tool = request.text_annotation_tool
    arrow_annotation_tool = request.arrow_annotation_tool
    projection_enabled = request.projection_enabled
    projection_type = request.projection_type
    projection_slice_count = request.projection_slice_count
    export_scale = request.export_scale
    scale_annotations_with_image = request.scale_annotations_with_image
    subwindow_annotation_managers = request.subwindow_annotation_managers
    window_center = None
    window_width = None
    if (
        window_level_option == "current"
        and current_window_center is not None
        and current_window_width is not None
    ):
        window_center = current_window_center
        window_width = current_window_width

    is_projection_image = False
    if projection_enabled and studies and study_uid and series_uid and slice_index is not None:
        image = _er.create_projection_for_export(
            dataset,
            studies,
            study_uid,
            series_uid,
            slice_index,
            projection_type,
            projection_slice_count,
            window_center,
            window_width,
            use_rescaled_values,
            image_inverted=request.image_inverted,
            lut=request.lut,
        )
        is_projection_image = image is not None
    else:
        image = DICOMProcessor.dataset_to_image(
            dataset,
            window_center=window_center,
            window_width=window_width,
            apply_rescale=use_rescaled_values,
            **grayscale_export_kwargs(
                dataset, request.image_inverted, request.lut, request.voi_from_dicom
            ),
        )

    if image is None:
        return None

    if not is_projection_image:
        image = _er.process_image_by_photometric_interpretation(image, dataset)
    image = invert_color_export_image(image, dataset, request.image_inverted)

    effective_scale = _er.effective_scale_for_image(image.width, image.height, export_scale)
    if effective_scale > 1.0:
        new_width = int(image.width * effective_scale)
        new_height = int(image.height * effective_scale)
        image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)

    if include_overlays:
        image = _er.render_overlays_and_rois(
            _er.RenderOverlaysRequest(
                image,
                dataset,
                roi_manager,
                overlay_manager,
                measurement_tool,
                config_manager,
                text_annotation_tool,
                arrow_annotation_tool,
                study_uid,
                series_uid,
                slice_index,
                total_slices,
                coordinate_scale=effective_scale,
                export_scale=effective_scale,
                scale_annotations_with_image=scale_annotations_with_image,
                projection_enabled=projection_enabled,
                projection_type=projection_type,
                projection_slice_count=projection_slice_count,
                studies=studies,
                subwindow_annotation_managers=subwindow_annotation_managers,
            )
        )
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
    elif image.mode == "RGBA":
        rgb = Image.new("RGB", image.size, (255, 255, 255))
        rgb.paste(image, mask=image.split()[3])
        image = rgb
    return image


def _append_png_frames(
    writer: Any,
    paths: Sequence[Path],
    cancel_event: threading.Event | None,
) -> None:
    """Append each PNG to ``writer``, expanding gray frames to RGB.

    Raises:
        RuntimeError: when ``cancel_event`` is set between frames.
    """
    for path in paths:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError(_MSG_EXPORT_CANCELLED)
        frame = imageio.imread(str(path))
        if getattr(frame, "ndim", 0) == 2:
            frame = np.stack([frame] * 3, axis=-1)
        writer.append_data(frame)


def _pin_ffmpeg_exe_for_encode() -> None:
    """
    Resolve FFmpeg and point imageio at it before an AVI, MP4, or MPG writer.

    ``user_env`` is left untouched. Any other found binary is written to
    ``IMAGEIO_FFMPEG_EXE`` so imageio does not fall through to its wheel lookup.

    Raises:
        RuntimeError: when no executable can be resolved.
    """
    ffmpeg_resolution = resolve_ffmpeg_exe()
    if ffmpeg_resolution.source == "missing" or ffmpeg_resolution.path is None:
        raise RuntimeError(_MSG_FFMPEG_MISSING)
    if ffmpeg_resolution.source != "user_env":
        os.environ["IMAGEIO_FFMPEG_EXE"] = str(ffmpeg_resolution.path)


def cine_export_skip_summary_message(
    frames_skipped: int,
    frames_saved: int,
) -> str | None:
    """
    Build user-facing text when cine export skipped one or more frames.

    Returns ``None`` when no informational message is appropriate (no skips).
    ``frames_saved`` is the count of PNG frames written for encoding.
    """
    if frames_skipped <= 0:
        return None
    if frames_saved <= 0:
        return (
            "No frames could be built for the selected range. "
            "There is nothing to encode."
        )
    return (
        f"{frames_skipped} frame(s) could not be built (for example the projection "
        f"slab was unavailable). The video contains the {frames_saved} frame(s) "
        "that could be built."
    )


def inform_cine_export_skip_summary(
    parent: Any,
    title: str,
    frames_skipped: int,
    frames_saved: int,
    *,
    export_cancelled: bool,
) -> None:
    """
    Show a single informational dialog for skipped cine frames, if warranted.

    When ``export_cancelled`` is True, does nothing (user already aborted export).
    """
    if export_cancelled:
        return
    message = cine_export_skip_summary_message(frames_skipped, frames_saved)
    if message is None:
        return
    QMessageBox.information(parent, title, message)


def encode_cine_video_from_png_paths(
    png_paths: Sequence[Path],
    output_path: str,
    video_format: str,
    fps: float,
    cancel_event: threading.Event | None = None,
    *,
    quality: int = CINE_VIDEO_QUALITY,
) -> None:
    """
    Stream-encoded video: read each PNG and append to an imageio writer.

    Runs safely in a **background thread** (no Qt objects). Uses imageio's FFmpeg
    plugin (imageio-ffmpeg); subprocesses are created **without** ``shell=True``.
    ``quality`` (1-10, 10 is best) applies to AVI, MP4, and MPG; GIF ignores it.

    Raises:
        RuntimeError: on missing inputs, cancel, or writer failures.
    """
    paths = [Path(p) for p in png_paths]
    if not paths:
        raise RuntimeError("No frames to encode.")
    fmt = video_format.upper()
    eff_fps = effective_fps_for_encoder(fmt, fps)

    if cancel_event and cancel_event.is_set():
        raise RuntimeError(_MSG_EXPORT_CANCELLED)

    if fmt == "GIF":
        duration_ms = gif_frame_duration_milliseconds(fmt, fps)
        writer = imageio.get_writer(
            output_path,
            format=cast(Any, "GIF"),
            mode="I",
            duration=duration_ms,
            loop=0,
        )
    elif fmt in ("AVI", "MP4", "MPG"):
        vid_codec, vid_extra = ffmpeg_codec_and_params_for_cine_container(fmt)
        _pin_ffmpeg_exe_for_encode()
        writer = imageio.get_writer(
            output_path,
            format=cast(Any, "FFMPEG"),
            mode="I",
            fps=eff_fps,
            codec=vid_codec,
            quality=quality,
            ffmpeg_params=vid_extra,
            ffmpeg_log_level="error",
        )
    else:
        raise RuntimeError(f"Unsupported video format: {video_format}")
    try:
        _append_png_frames(writer, paths, cancel_event)
    finally:
        writer.close()


def safe_remove_partial_output(path: str) -> None:
    """Delete a partially written file if it exists."""
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def cleanup_temp_frame_dir(temp_dir: str | None) -> None:
    if temp_dir and os.path.isdir(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)


def describe_focused_cine_export_blocker(app: Any) -> str | None:
    """
    If cine export should be disabled, return a short user-facing reason; else ``None``.

    Mirrors **Save MPR as DICOM** gating: wrong mode or non-cine-capable series.
    """
    idx = int(app.get_focused_subwindow_index())
    data = app.subwindow_data.get(idx, {})
    if bool(data.get("is_mpr")):
        return (
            "The focused window is an MPR view.\n"
            "Focus a multi-frame 2D series and try again."
        )
    study_uid = str(data.get("current_study_uid") or "")
    series_uid = str(data.get("current_series_uid") or "")
    studies = getattr(app, "current_studies", None)
    if not getattr(app, "cine_player", None):
        return "Cine export is not available."
    if not app.cine_player.is_cine_capable(studies, study_uid, series_uid):
        return (
            "The focused window has no multi-frame cine series to export.\n"
            "Load a series with multiple frames or slices first."
        )
    return None
