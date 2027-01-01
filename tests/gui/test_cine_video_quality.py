"""The default cine video quality, checked with the real imageio encoder."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from gui.cine_video_export import encode_cine_video_from_png_paths


@pytest.mark.parametrize("fmt,ext", [("AVI", ".avi"), ("MP4", ".mp4"), ("MPG", ".mpg")])
def test_video_quality_reaches_the_encoder(
    tmp_path: Path, fmt: str, ext: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The default quality writes more data than imageio's own default of 5."""
    rng = np.random.default_rng(0)
    pngs = []
    for i in range(6):
        p = tmp_path / f"n{i}.png"
        arr = rng.integers(0, 256, size=(128, 128, 3), dtype=np.uint8)
        Image.fromarray(arr).save(p)
        pngs.append(p)

    default = tmp_path / f"default{ext}"
    encode_cine_video_from_png_paths(pngs, str(default), fmt, fps=25.0)
    monkeypatch.setattr("gui.cine_video_export.CINE_VIDEO_QUALITY", 5)
    lower = tmp_path / f"lower{ext}"
    encode_cine_video_from_png_paths(pngs, str(lower), fmt, fps=25.0)

    assert default.stat().st_size > lower.stat().st_size * 1.2
