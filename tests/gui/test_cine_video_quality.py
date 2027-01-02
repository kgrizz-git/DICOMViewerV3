"""Cine video quality choices, checked with the real imageio encoder."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from gui.cine_video_export import (
    CINE_VIDEO_QUALITY,
    CINE_VIDEO_QUALITY_CHOICES,
    encode_cine_video_from_png_paths,
)


def test_quality_choices_are_best_first_and_start_at_the_default() -> None:
    values = [quality for _label, quality in CINE_VIDEO_QUALITY_CHOICES]
    assert [label for label, _quality in CINE_VIDEO_QUALITY_CHOICES] == [
        "Best",
        "Balanced",
        "Smaller file",
    ]
    assert values == [10, 8, 5]
    assert values[0] == CINE_VIDEO_QUALITY


@pytest.mark.parametrize("fmt,ext", [("AVI", ".avi"), ("MP4", ".mp4"), ("MPG", ".mpg")])
def test_video_quality_reaches_the_encoder(tmp_path: Path, fmt: str, ext: str) -> None:
    """Each better choice writes more data, and the default equals Best."""
    rng = np.random.default_rng(0)
    pngs = []
    for i in range(6):
        p = tmp_path / f"n{i}.png"
        arr = rng.integers(0, 256, size=(128, 128, 3), dtype=np.uint8)
        Image.fromarray(arr).save(p)
        pngs.append(p)

    sizes = []
    for label, quality in CINE_VIDEO_QUALITY_CHOICES:
        out = tmp_path / f"{label}{ext}"
        encode_cine_video_from_png_paths(pngs, str(out), fmt, fps=25.0, quality=quality)
        sizes.append(out.stat().st_size)
    default = tmp_path / f"default{ext}"
    encode_cine_video_from_png_paths(pngs, str(default), fmt, fps=25.0)

    best, balanced, smaller = sizes
    assert best > balanced * 1.2
    assert balanced > smaller * 1.2
    assert default.stat().st_size == best
