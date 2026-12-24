"""Synthetic enhanced multi-frame dataset shared by the tag-tree scaling tests."""

from __future__ import annotations

from pydicom.dataset import Dataset
from pydicom.sequence import Sequence


def enhanced_multiframe_dataset(frame_count: int) -> Dataset:
    """Build an enhanced multi-frame dataset with per-frame functional groups."""
    frames = []
    for frame_index in range(frame_count):
        plane_position = Dataset()
        plane_position.ImagePositionPatient = [0.0, 0.0, float(frame_index)]
        pixel_measures = Dataset()
        pixel_measures.PixelSpacing = [0.5, 0.5]
        pixel_measures.SliceThickness = "1.0"
        frame_content = Dataset()
        frame_content.InStackPositionNumber = frame_index + 1
        frame_content.StackID = "1"

        frame = Dataset()
        frame.PlanePositionSequence = Sequence([plane_position])
        frame.PixelMeasuresSequence = Sequence([pixel_measures])
        frame.FrameContentSequence = Sequence([frame_content])
        frames.append(frame)

    dataset = Dataset()
    dataset.PerFrameFunctionalGroupsSequence = Sequence(frames)
    return dataset
