"""One entry per file in a loaded DICOM series, in displayed slice order.

Feeds the DICOM File Info dialog's "Files in this Series" list. The builder is
pure (datasets + the organizer's path map in, immutable entries out); the app
adapter wraps it in a lazy :class:`SeriesFileSource` so the dialog only pays for
the list when the user expands it.

Inputs:
    - ``DICOMOrganizer.studies[study][series]`` (display order) and
      ``DICOMOrganizer.file_paths``.

Outputs:
    - ``SeriesFileEntry`` rows, one per distinct file, with the slice positions
      and multi-frame range for each file.

Requirements:
    - No Qt and no ``gui`` import; ``core`` only.
"""

from __future__ import annotations

import os
import weakref
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

FILE_PATH_UNAVAILABLE = "(file path unavailable)"

# Multi-frame instance keys use ``base InstanceNumber * 10000 + frame index``.
_FRAME_KEY_STRIDE = 10_000


@dataclass(frozen=True, slots=True)
class SeriesFileEntry:
    """One file in a series, with its slice positions in display order."""

    key: str | None
    """``normalize_series_file_path(path)``; ``None`` for the pathless aggregate row."""

    path: str | None
    """Path as resolved (display, tooltip, copy). ``None`` when unavailable."""

    display_name: str
    instance_number: int | None
    slice_first: int
    """Zero-based position of this file's first slice in the series list."""
    slice_last: int
    """Zero-based position of this file's last slice in the series list."""
    slice_count: int
    """Distinct slices (frames) mapping to this file; the honest frame count."""
    frame_first: int | None
    frame_last: int | None


@dataclass(frozen=True, slots=True)
class SeriesGeneration:
    """Identity of one loaded version of a series list, holding no datasets.

    ``list_id`` alone is unsafe (CPython reuses ids after GC), and lists cannot
    be weak-referenced, so liveness is proved by a **weak** reference to one
    member dataset: it does not keep the dataset or its pixel data alive, and a
    dead referent means the old generation is gone. ``count`` and ``list_id``
    change on append/replace; the referent check prevents a reused list id from
    matching a different load.
    """

    count: int
    list_id: int
    first_dataset: weakref.ReferenceType[Any] | None

    def matches(self, other: SeriesGeneration | None) -> bool:
        """True when *other* describes the same live series list."""
        if other is None or self.count != other.count or self.list_id != other.list_id:
            return False
        if self.first_dataset is None or other.first_dataset is None:
            # Without a live-member proof a generation must never match.
            return False
        referent = self.first_dataset()
        return referent is not None and referent is other.first_dataset()


@dataclass(frozen=True, slots=True)
class SeriesFileSource:
    """Lazy source for one series' file list."""

    series_id: tuple[str, str, int]
    """``(study_uid, series_key, dataset_count)``; any change invalidates the list."""
    entries: Callable[[], list[SeriesFileEntry]]
    """Builds the full file list; only call when the list is (or becomes) visible."""
    dataset_count: Callable[[], int]
    """Cheap current slice count, for the collapsed header after an additive load."""
    generation: Callable[[], SeriesGeneration | None]
    """Current loaded version of the series list (no dataset retained)."""


def normalize_series_file_path(path: str) -> str:
    """Grouping/lookup key; mirrors ``DICOMOrganizer._normalize_file_path``."""
    return os.path.normpath(os.path.abspath(path))


def _tag_int(dataset: Any, name: str) -> int | None:
    """Best-effort integer DICOM value (``"3"`` and ``3`` both give ``3``)."""
    try:
        value = getattr(dataset, name, None)
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _instance_key(dataset: Any, fallback_index: int) -> int:
    """Mirror of ``DICOMOrganizer._get_instance_identifier``."""
    frame_index = getattr(dataset, "_frame_index", None)
    original = getattr(dataset, "_original_dataset", None)
    if isinstance(frame_index, int) and original is not None:
        base = _tag_int(original, "InstanceNumber")
        return (base if base is not None else 0) * _FRAME_KEY_STRIDE + frame_index
    instance = _tag_int(dataset, "InstanceNumber")
    return instance if instance is not None else fallback_index


def _resolve_path(
    dataset: Any,
    file_paths: Mapping[tuple[str, str, int], str],
    study_uid: str,
    series_key: str,
    index: int,
) -> str | None:
    """Path for one dataset: its own ``filename`` first, then the organizer map."""
    path = getattr(dataset, "filename", None)
    if isinstance(path, str) and path:
        return path
    mapped = file_paths.get((study_uid, series_key, _instance_key(dataset, index)))
    return mapped or None


def build_series_file_entries(
    datasets: Sequence[Dataset],
    file_paths: Mapping[tuple[str, str, int], str],
    study_uid: str,
    series_key: str,
) -> list[SeriesFileEntry]:
    """One entry per distinct file, in the organizer's display (slice) order.

    Frames of a multi-frame file collapse into one entry; unresolved datasets
    aggregate into a single trailing ``FILE_PATH_UNAVAILABLE`` row.
    """
    ordered: list[SeriesFileEntry] = []
    position_by_key: dict[str, int] = {}
    frame_indexes: dict[str, set[int]] = {}
    unresolved: list[int] = []

    for index, dataset in enumerate(datasets):
        path = _resolve_path(dataset, file_paths, study_uid, series_key, index)
        if not path:
            unresolved.append(index)
            continue
        key = normalize_series_file_path(path)
        position = position_by_key.get(key)
        if position is None:
            base = getattr(dataset, "_original_dataset", dataset)
            ordered.append(
                SeriesFileEntry(
                    key=key,
                    path=path,
                    display_name=Path(path).name or path,
                    instance_number=_tag_int(base, "InstanceNumber"),
                    slice_first=index,
                    slice_last=index,
                    slice_count=1,
                    frame_first=None,
                    frame_last=None,
                )
            )
            position_by_key[key] = len(ordered) - 1
            frame_indexes[key] = set()
        else:
            entry = ordered[position]
            ordered[position] = replace(
                entry, slice_last=index, slice_count=entry.slice_count + 1
            )
        frame_index = getattr(dataset, "_frame_index", None)
        if isinstance(frame_index, int):
            frame_indexes[key].add(frame_index)

    for key, indexes in frame_indexes.items():
        if indexes:
            position = position_by_key[key]
            ordered[position] = replace(
                ordered[position], frame_first=min(indexes), frame_last=max(indexes)
            )

    if unresolved:
        ordered.append(
            SeriesFileEntry(
                key=None,
                path=None,
                display_name=FILE_PATH_UNAVAILABLE,
                instance_number=None,
                slice_first=unresolved[0],
                slice_last=unresolved[-1],
                slice_count=len(unresolved),
                frame_first=None,
                frame_last=None,
            )
        )
    return ordered


def make_series_file_source(
    app: Any, study_uid: str | None, series_uid: str | None
) -> SeriesFileSource | None:
    """Lazy source for the loaded series, or ``None`` when it is not loaded."""
    if not study_uid or not series_uid:
        return None
    studies = getattr(app, "current_studies", None) or {}
    series = studies.get(study_uid, {}).get(series_uid)
    if not series:
        return None

    def entries() -> list[SeriesFileEntry]:
        # Re-read both maps at call time: organize() replaces the path dict and
        # additive loads replace the series list.
        current = (
            (getattr(app, "current_studies", None) or {})
            .get(study_uid, {})
            .get(series_uid)
        )
        if not current:
            return []
        return build_series_file_entries(
            current, app.dicom_organizer.file_paths, study_uid, series_uid
        )

    def dataset_count() -> int:
        current = (
            (getattr(app, "current_studies", None) or {})
            .get(study_uid, {})
            .get(series_uid)
        )
        return len(current) if current else 0

    def generation() -> SeriesGeneration | None:
        current = (
            (getattr(app, "current_studies", None) or {})
            .get(study_uid, {})
            .get(series_uid)
        )
        if not current:
            return None
        return SeriesGeneration(
            count=len(current),
            list_id=id(current),
            # Weak reference only: the token must not keep datasets (pixels) alive.
            first_dataset=weakref.ref(current[0]),
        )

    return SeriesFileSource(
        series_id=(study_uid, series_uid, len(series)),
        entries=entries,
        dataset_count=dataset_count,
        generation=generation,
    )
