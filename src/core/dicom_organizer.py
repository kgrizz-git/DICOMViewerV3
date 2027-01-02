"""
DICOM Series and Study Organizer

This module organizes DICOM files into studies and series based on their metadata.
Groups files by StudyInstanceUID and composite series keys (SeriesInstanceUID + SeriesNumber),
and sorts slices by InstanceNumber or SliceLocation.

Inputs:
    - List of pydicom.Dataset objects
    
Outputs:
    - Organized structure: Studies -> Series -> Slices
    - Sorted slice lists
    
Requirements:
    - pydicom library
    - typing for type hints
"""

import os
import uuid
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from pydicom.dataset import Dataset

from core.multiframe_handler import (
    FrameType,
    classify_frame_type,
    create_frame_dataset,
    get_frame_content_time,
    get_frame_count,
    get_frame_diffusion_b_value,
    get_frame_nominal_cardiac_trigger_time_ms,
    get_frame_trigger_time_ms,
    is_multiframe,
)
from utils.dicom_utils import get_composite_series_key
from utils.perf_timer import perf_mark, perf_timer

_OrganizeBatchResult = tuple[
    dict[str, dict[str, list[Dataset]]], dict[tuple[str, str, int], str],
    dict[str, list[Dataset]], dict[str, list[Dataset]],
]


@dataclass
class MergeResult:
    """
    Result of merging a new batch of DICOM files into the organizer.

    Used for additive loading: new_series and appended_series tell the caller
    what changed so the UI can update only affected subwindows.
    """
    new_series: list[tuple[str, str]]  # (study_uid, series_key) for brand-new series
    appended_series: list[tuple[str, str]]  # (study_uid, series_key) where slices were merged in
    skipped_file_count: int  # files whose paths were already in loaded_file_paths
    added_file_count: int  # files actually ingested


@dataclass(frozen=True)
class _BatchSeries:
    """One organized incoming series and the file-path mappings produced with it."""
    study_uid: str
    base_key: str
    datasets: list[Dataset]
    file_paths: dict[tuple[str, str, int], str]


@dataclass(frozen=True)
class MultiFrameSeriesInfo:
    """Per-series summary of multi-frame structure."""
    instance_count: int
    max_frame_count: int
    frame_type: FrameType = FrameType.UNKNOWN


class DICOMOrganizer:
    """
    Organizes DICOM files into studies and series.
    
    Groups files by:
    - StudyInstanceUID (studies)
    - Composite series key (SeriesInstanceUID + SeriesNumber) for series within studies
    - Sorts slices by InstanceNumber or SliceLocation
    
    The composite series key combines SeriesInstanceUID with SeriesNumber to handle
    edge cases where the same SeriesInstanceUID appears with different SeriesNumber
    values, which should be treated as separate series.
    """

    def __init__(self):
        """Initialize the organizer."""
        self.studies: dict[str, dict[str, list[Dataset]]] = {}
        self.file_paths: dict[tuple[str, str, int], str] = {}  # (study_uid, series_uid, instance_num) -> path
        self.series_multiframe_info: dict[tuple[str, str], MultiFrameSeriesInfo] = {}
        # Storage for Presentation State and Key Object files
        self.presentation_states: dict[str, list[Dataset]] = {}  # Keyed by StudyInstanceUID
        self.key_objects: dict[str, list[Dataset]] = {}  # Keyed by StudyInstanceUID
        # Multi-study additive loading: track loaded paths and source dirs per series
        self.loaded_file_paths: set[str] = set()
        self.series_source_dirs: dict[tuple[str, str], str] = {}  # (study_uid, series_key) -> source_dir
        self._disambiguation_counters: dict[tuple[str, str], int] = {}  # (study_uid, base_series_key) -> next suffix

    @staticmethod
    def _identity_seed_for_synthetic_uids(
        dataset: Dataset,
        idx: int,
        file_path: str | None,
    ) -> str:
        """Stable seed for synthetic UIDs when SOPInstanceUID is missing."""
        sop = getattr(dataset, "SOPInstanceUID", None)
        if sop:
            s = str(sop).strip()
            if s:
                return s
        file_meta = getattr(dataset, "file_meta", None)
        if file_meta is not None:
            ms_sop = getattr(file_meta, "MediaStorageSOPInstanceUID", None)
            if ms_sop:
                s = str(ms_sop).strip()
                if s:
                    return s
        if file_path:
            return f"path:{os.path.normpath(os.path.abspath(file_path))}"
        return f"index:{idx}"

    @staticmethod
    def _synthetic_uid_from_seed(seed: str, role: str) -> str:
        """Return a valid DICOM UID (``2.25.<integer>``) derived deterministically from *seed*."""
        n = uuid.uuid5(uuid.NAMESPACE_URL, f"DICOMViewerV3:{role}:{seed}").int  # old app name: changing it changes the UIDs
        return f"2.25.{n}"

    def _ensure_study_and_series_uids(
        self,
        dataset: Dataset,
        idx: int,
        file_path: str | None,
    ) -> None:
        """
        Ensure StudyInstanceUID and SeriesInstanceUID exist on *dataset*.

        Some SR and secondary-capture exports omit one or both UIDs; without them the
        organizer skips the file (empty navigator) while paths may still be counted as loaded.
        """
        seed = self._identity_seed_for_synthetic_uids(dataset, idx, file_path)
        study_uid = self._get_tag_value(dataset, "StudyInstanceUID", "")
        if not study_uid or not str(study_uid).strip():
            dataset.StudyInstanceUID = self._synthetic_uid_from_seed(seed, "StudyInstanceUID")
        series_uid = self._get_tag_value(dataset, "SeriesInstanceUID", "")
        if not series_uid or not str(series_uid).strip():
            dataset.SeriesInstanceUID = self._synthetic_uid_from_seed(
                f"{seed}:SeriesInstanceUID",
                "SeriesInstanceUID",
            )

    def organize(self, datasets: list[Dataset], file_paths: list[str] | None = None) -> dict[str, dict[str, list[Dataset]]]:
        """
        Organize datasets into studies and series.
        
        Args:
            datasets: List of pydicom.Dataset objects
            file_paths: Optional list of file paths corresponding to datasets
            
        Returns:
            Dictionary structure: {StudyInstanceUID: {composite_series_key: [sorted_datasets]}}
            where composite_series_key is "SeriesInstanceUID_SeriesNumber" or "SeriesInstanceUID"
        """
        self.studies = {}
        self.file_paths = {}
        self.series_multiframe_info = {}
        self.presentation_states = {}
        self.key_objects = {}
        batch_studies, batch_fp, batch_ps, batch_ko = self._organize_files_into_batch(datasets, file_paths)
        self.studies = batch_studies
        self.file_paths = batch_fp
        self.series_multiframe_info = self._build_series_multiframe_info_map(batch_studies)
        self.presentation_states = batch_ps
        self.key_objects = batch_ko
        return self.studies

    def _organize_files_into_batch(
        self,
        datasets: list[Dataset],
        file_paths_input: list[str] | None = None,
    ) -> _OrganizeBatchResult:
        """Organize a batch without modifying instance state. Returns (batch_studies, batch_file_paths, batch_ps, batch_ko)."""
        batch_studies: dict[str, dict[str, list[Dataset]]] = {}
        batch_file_paths: dict[tuple[str, str, int], str] = {}
        batch_ps: dict[str, list[Dataset]] = {}
        batch_ko: dict[str, list[Dataset]] = {}
        study_dict: dict[str, dict[str, list[tuple[Dataset, str | None]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        total_frame_wrappers = 0

        # SOP Class UIDs for Presentation States and Key Objects
        GRAYSCALE_PRESENTATION_STATE_UID = '1.2.840.10008.5.1.4.1.1.11.1'
        COLOR_PRESENTATION_STATE_UID = '1.2.840.10008.5.1.4.1.1.11.2'
        KEY_OBJECT_SELECTION_UID = '1.2.840.10008.5.1.4.1.1.88.59'

        with perf_timer("first_paint.merge_batch.organize.scan_and_split"):
            for idx, dataset in enumerate(datasets):
                # Check SOP Class UID to identify file type
                sop_class_uid = self._get_tag_value(dataset, "SOPClassUID", "")
                sop_class_uid_str = str(sop_class_uid)

                # Handle Presentation State files - use exact match
                if sop_class_uid_str in (
                    GRAYSCALE_PRESENTATION_STATE_UID,
                    COLOR_PRESENTATION_STATE_UID,
                ):
                    study_uid = self._get_tag_value(dataset, "StudyInstanceUID", "")
                    if study_uid:
                        if study_uid not in batch_ps:
                            batch_ps[study_uid] = []
                        batch_ps[study_uid].append(dataset)
                        # print(f"[ANNOTATIONS] Detected Presentation State file (SOP Class: {sop_class_uid_str[:50]}...)")
                    # Skip adding to image series (they're metadata files)
                    continue

                # Handle Key Object Selection Document files - use exact match
                if sop_class_uid_str == KEY_OBJECT_SELECTION_UID:
                    study_uid = self._get_tag_value(dataset, "StudyInstanceUID", "")
                    if study_uid:
                        if study_uid not in batch_ko:
                            batch_ko[study_uid] = []
                        batch_ko[study_uid].append(dataset)
                        # print(f"[ANNOTATIONS] Detected Key Object file (SOP Class: {sop_class_uid_str[:50]}...)")
                    # Skip adding to image series (they're metadata files)
                    continue

                file_path = file_paths_input[idx] if file_paths_input and idx < len(file_paths_input) else None
                self._ensure_study_and_series_uids(dataset, idx, file_path)

                # Get study UID and composite series key for image files
                study_uid = self._get_tag_value(dataset, "StudyInstanceUID", "")
                series_uid = self._get_tag_value(dataset, "SeriesInstanceUID", "")

                if not study_uid or not series_uid:
                    continue

                # Generate composite series key (includes SeriesNumber if available)
                composite_series_key = get_composite_series_key(dataset)

                if is_multiframe(dataset):
                    num_frames = get_frame_count(dataset)
                    total_frame_wrappers += num_frames
                    perf_mark(
                        "first_paint.merge_batch.organize.multiframe_detected",
                        dataset_index=idx,
                        frames=num_frames,
                    )
                    with perf_timer("first_paint.merge_batch.organize.create_frame_wrappers"):
                        for frame_index in range(num_frames):
                            # Create a frame-specific dataset wrapper
                            frame_dataset = create_frame_dataset(dataset, frame_index)
                            if frame_dataset is not None:
                                # Store frame index in dataset for reference
                                frame_dataset._frame_index = frame_index
                                frame_dataset._original_dataset = dataset
                                # Add frame to the series using composite key
                                study_dict[study_uid][composite_series_key].append((frame_dataset, file_path))
                else:
                    # Single-frame file - add as-is using composite key
                    study_dict[study_uid][composite_series_key].append((dataset, file_path))

        perf_mark(
            "first_paint.merge_batch.organize.scan_summary",
            input_datasets=len(datasets),
            frame_wrappers=total_frame_wrappers,
            studies=len(study_dict),
            series=sum(len(series_dict) for series_dict in study_dict.values()),
        )

        with perf_timer("first_paint.merge_batch.organize.sort_and_map"):
            for study_uid, series_dict in study_dict.items():
                batch_studies[study_uid] = {}
                for composite_series_key, slice_list in series_dict.items():
                    with perf_timer("first_paint.merge_batch.organize.sort_series"):
                        sorted_slices = self._sort_slices(slice_list)
                    batch_studies[study_uid][composite_series_key] = [ds for ds, _ in sorted_slices]
                    for idx, (ds, path) in enumerate(sorted_slices):
                        if path:
                            if hasattr(ds, '_frame_index') and hasattr(ds, '_original_dataset'):
                                base_instance = self._get_tag_value(ds._original_dataset, "InstanceNumber", 0)
                                frame_index = ds._frame_index
                                instance_num = int(base_instance) * 10000 + frame_index
                            else:
                                instance_num = self._get_tag_value(ds, "InstanceNumber", idx)
                            batch_file_paths[(study_uid, composite_series_key, instance_num)] = path
        return (batch_studies, batch_file_paths, batch_ps, batch_ko)

    def _get_instance_identifier(self, ds: Dataset, idx_fallback: int) -> int:
        """Return the instance number used as part of the file_paths key for this dataset."""
        if hasattr(ds, '_frame_index') and hasattr(ds, '_original_dataset'):
            base_instance = self._get_tag_value(ds._original_dataset, "InstanceNumber", 0)
            return int(base_instance) * 10000 + ds._frame_index
        return self._get_tag_value(ds, "InstanceNumber", idx_fallback)

    @staticmethod
    def _normalize_file_path(path: str) -> str:
        """Return the canonical form used for the additive-load deduplication set."""
        return os.path.normpath(os.path.abspath(path))

    def _filter_new_batch_inputs(
        self,
        datasets: list[Dataset],
        file_paths_input: list[str] | None,
        result: MergeResult,
    ) -> tuple[list[Dataset], list[str] | None]:
        """Exclude already-loaded paths while retaining the existing missing-path behavior."""
        datasets_new: list[Dataset] = []
        file_paths_new: list[str] | None = [] if file_paths_input is not None else None
        with perf_timer("first_paint.merge_batch.dedup_filter"):
            for idx, ds in enumerate(datasets):
                path = (
                    file_paths_input[idx]
                    if file_paths_input is not None and idx < len(file_paths_input)
                    else None
                )
                if path and self._normalize_file_path(path) in self.loaded_file_paths:
                    result.skipped_file_count += 1
                    continue
                datasets_new.append(ds)
                if file_paths_new is not None and path is not None:
                    file_paths_new.append(path)
        return datasets_new, file_paths_new

    def _series_dataset_path_tuples(
        self,
        study_uid: str,
        series_key: str,
        datasets: list[Dataset],
        file_paths: dict[tuple[str, str, int], str],
    ) -> list[tuple[Dataset, str | None]]:
        """Build sortable dataset/path tuples using the organizer's instance-key convention."""
        return [
            (
                ds,
                file_paths.get((study_uid, series_key, self._get_instance_identifier(ds, idx))),
            )
            for idx, ds in enumerate(datasets)
        ]

    def _add_batch_file_path_mappings(
        self,
        batch_series: _BatchSeries,
        effective_key: str,
    ) -> None:
        """Copy a batch's path mappings, replacing the key for a disambiguated series."""
        for (study_uid, series_key, instance_num), path in batch_series.file_paths.items():
            if study_uid == batch_series.study_uid and series_key == batch_series.base_key:
                self.file_paths[(study_uid, effective_key, instance_num)] = path

    def _update_merged_series_metadata(self, study_uid: str, series_key: str) -> None:
        """Refresh the cached multi-frame summary after changing one series."""
        with perf_timer("first_paint.merge_batch.apply.update_multiframe_info"):  # NOSONAR(S1192) - privacy AST gate requires literal perf labels
            self._update_series_multiframe_info(study_uid, series_key)

    def _append_batch_series(
        self,
        batch_series: _BatchSeries,
        effective_key: str,
        result: MergeResult,
    ) -> None:
        """Append a same-source series, re-sort it, and preserve its existing path mappings."""
        study_uid = batch_series.study_uid
        existing_datasets = self.studies[study_uid][effective_key]
        existing_tuples = self._series_dataset_path_tuples(
            study_uid, effective_key, existing_datasets, self.file_paths
        )
        new_tuples = self._series_dataset_path_tuples(
            study_uid,
            batch_series.base_key,
            batch_series.datasets,
            batch_series.file_paths,
        )
        with perf_timer("first_paint.merge_batch.apply.resort_appended_series"):
            sorted_slices = self._sort_slices(existing_tuples + new_tuples)
        self.studies[study_uid][effective_key] = [dataset for dataset, _ in sorted_slices]
        self._add_batch_file_path_mappings(batch_series, effective_key)
        self._update_merged_series_metadata(study_uid, effective_key)
        result.appended_series.append((study_uid, effective_key))

    def _create_batch_series(
        self,
        batch_series: _BatchSeries,
        effective_key: str,
        source_dir: str,
        result: MergeResult,
    ) -> None:
        """Store a new base or source-disambiguated series and its batch metadata."""
        study_uid = batch_series.study_uid
        self.series_source_dirs[(study_uid, effective_key)] = source_dir
        self.studies[study_uid][effective_key] = batch_series.datasets
        self._add_batch_file_path_mappings(batch_series, effective_key)
        self._update_merged_series_metadata(study_uid, effective_key)
        result.new_series.append((study_uid, effective_key))

    def _find_source_variant_key(
        self,
        study_uid: str,
        base_key: str,
        source_dir: str,
    ) -> str | None:
        """Return the existing source-specific series key for an incoming batch."""
        variant_prefix = f"{base_key}_v"
        for (known_study_uid, series_key), known_source_dir in self.series_source_dirs.items():
            if (
                known_study_uid == study_uid
                and known_source_dir == source_dir
                and series_key.startswith(variant_prefix)
                and series_key in self.studies[study_uid]
            ):
                return series_key
        return None

    def _merge_batch_series(
        self,
        batch_series: _BatchSeries,
        source_dir: str,
        result: MergeResult,
    ) -> None:
        """Merge one incoming series as an append, new base series, or source variant."""
        study_uid = batch_series.study_uid
        base_key = batch_series.base_key
        existing_source = self.series_source_dirs.get((study_uid, base_key))
        if existing_source is not None and existing_source != source_dir:
            existing_variant_key = self._find_source_variant_key(
                study_uid,
                base_key,
                source_dir,
            )
            if existing_variant_key is not None:
                self._append_batch_series(batch_series, existing_variant_key, result)
                return
            suffix = self._disambiguation_counters.get((study_uid, base_key), 2)
            effective_key = f"{base_key}_v{suffix}"
            self._disambiguation_counters[(study_uid, base_key)] = suffix + 1
            self._create_batch_series(
                batch_series,
                effective_key,
                source_dir,
                result,
            )
        elif base_key in self.studies[study_uid]:
            self.series_source_dirs[(study_uid, base_key)] = source_dir
            self._append_batch_series(batch_series, base_key, result)
        else:
            self._create_batch_series(
                batch_series,
                base_key,
                source_dir,
                result,
            )

    def _record_loaded_file_paths(self, file_paths: list[str] | None) -> int:
        """Record normalized source paths and return the count of distinct additions."""
        with perf_timer("first_paint.merge_batch.record_loaded_paths"):
            added_paths = {
                self._normalize_file_path(path)
                for path in file_paths or []
            }
            self.loaded_file_paths.update(added_paths)
        return len(added_paths)

    def merge_batch(
        self,
        datasets: list[Dataset],
        file_paths_input: list[str] | None = None,
        source_dir: str = "",
    ) -> MergeResult:
        """
        Merge a new batch of DICOM files into existing organizer state.
        Skips files whose path is already in loaded_file_paths.
        Same series from a different source_dir becomes a separate series (disambiguation suffix).
        """
        result = MergeResult(
            new_series=[],
            appended_series=[],
            skipped_file_count=0,
            added_file_count=0,
        )
        if not datasets:
            return result

        datasets_new, file_paths_new = self._filter_new_batch_inputs(
            datasets, file_paths_input, result
        )

        if not datasets_new:
            return result

        perf_mark(
            "first_paint.merge_batch.input_summary",
            input_datasets=len(datasets),
            new_datasets=len(datasets_new),
            skipped_files=result.skipped_file_count,
        )
        with perf_timer("first_paint.merge_batch.organize_batch"):
            batch_studies, batch_fp, batch_ps, batch_ko = self._organize_files_into_batch(datasets_new, file_paths_new)

        with perf_timer("first_paint.merge_batch.apply_batch"):
            for study_uid, series_dict in batch_studies.items():
                self.studies.setdefault(study_uid, {})
                for base_key, new_datasets_list in series_dict.items():
                    self._merge_batch_series(
                        _BatchSeries(study_uid, base_key, new_datasets_list, batch_fp),
                        source_dir,
                        result,
                    )

        self.presentation_states.update(batch_ps)
        self.key_objects.update(batch_ko)

        result.added_file_count = self._record_loaded_file_paths(file_paths_new)
        perf_mark(
            "first_paint.merge_batch.result_summary",
            new_series=len(result.new_series),
            appended_series=len(result.appended_series),
            added_files=result.added_file_count,
        )
        return result

    def remove_series(self, study_uid: str, series_key: str) -> None:
        """Remove one series and its file_paths; if study becomes empty, remove the study."""
        if study_uid not in self.studies or series_key not in self.studies[study_uid]:
            return
        paths_to_remove: set[str] = set()
        keys_to_del = [k for k in self.file_paths if k[0] == study_uid and k[1] == series_key]
        for k in keys_to_del:
            path = self.file_paths.pop(k)
            if path:
                paths_to_remove.add(os.path.normpath(os.path.abspath(path)))
        self.loaded_file_paths -= paths_to_remove
        self.series_source_dirs.pop((study_uid, series_key), None)
        self.series_multiframe_info.pop((study_uid, series_key), None)
        del self.studies[study_uid][series_key]
        if not self.studies[study_uid]:
            self.remove_study(study_uid)

    def remove_study(self, study_uid: str) -> None:
        """Remove a study and all its series, file_paths, PS/KO."""
        if study_uid not in self.studies:
            return
        series_keys = list(self.studies[study_uid].keys())
        paths_to_remove: set[str] = set()
        keys_to_del = [k for k in self.file_paths if k[0] == study_uid]
        for k in keys_to_del:
            path = self.file_paths.pop(k)
            if path:
                paths_to_remove.add(os.path.normpath(os.path.abspath(path)))
        self.loaded_file_paths -= paths_to_remove
        for sk in series_keys:
            self.series_source_dirs.pop((study_uid, sk), None)
            self.series_multiframe_info.pop((study_uid, sk), None)
        del self.studies[study_uid]
        self.presentation_states.pop(study_uid, None)
        self.key_objects.pop(study_uid, None)
        for key in list(self._disambiguation_counters.keys()):
            if key[0] == study_uid:
                del self._disambiguation_counters[key]

    def clear(self) -> None:
        """Reset all organizer state (studies, file_paths, PS/KO, loaded paths, source dirs)."""
        self.studies = {}
        self.file_paths = {}
        self.series_multiframe_info = {}
        self.presentation_states = {}
        self.key_objects = {}
        self.loaded_file_paths = set()
        self.series_source_dirs = {}
        self._disambiguation_counters = {}

    def _build_series_multiframe_info_map(
        self,
        studies: dict[str, dict[str, list[Dataset]]],
    ) -> dict[tuple[str, str], MultiFrameSeriesInfo]:
        """Build per-series multiframe metadata for a studies dictionary."""
        info_map: dict[tuple[str, str], MultiFrameSeriesInfo] = {}
        for study_uid, series_dict in studies.items():
            for series_key, datasets in series_dict.items():
                info_map[(study_uid, series_key)] = self._compute_series_multiframe_info(datasets)
        return info_map

    def _compute_series_multiframe_info(self, datasets: list[Dataset]) -> MultiFrameSeriesInfo:
        """Compute instance and frame counts for one organized series."""
        if not datasets:
            return MultiFrameSeriesInfo(instance_count=0, max_frame_count=1, frame_type=FrameType.UNKNOWN)

        seen_original_ids: set[int] = set()
        instance_count = 0
        max_frame_count = 1
        frame_types: set[FrameType] = set()

        for dataset in datasets:
            original_dataset = getattr(dataset, '_original_dataset', dataset)
            original_id = id(original_dataset)
            if original_id in seen_original_ids:
                continue
            seen_original_ids.add(original_id)
            instance_count += 1
            max_frame_count = max(max_frame_count, get_frame_count(original_dataset))
            frame_types.add(classify_frame_type(original_dataset))

        if len(frame_types) == 1:
            frame_type = next(iter(frame_types))
        else:
            frame_type = FrameType.UNKNOWN

        return MultiFrameSeriesInfo(
            instance_count=instance_count,
            max_frame_count=max_frame_count,
            frame_type=frame_type,
        )

    def _update_series_multiframe_info(self, study_uid: str, series_key: str) -> None:
        """Refresh cached multiframe metadata for one series."""
        datasets = self.studies.get(study_uid, {}).get(series_key, [])
        if not datasets:
            self.series_multiframe_info.pop((study_uid, series_key), None)
            return
        self.series_multiframe_info[(study_uid, series_key)] = self._compute_series_multiframe_info(datasets)

    def get_series_multiframe_info(self, study_uid: str, series_key: str) -> MultiFrameSeriesInfo | None:
        """Return cached multiframe metadata for a series, if available."""
        return self.series_multiframe_info.get((study_uid, series_key))

    def get_multiframe_display_context(
        self,
        study_uid: str,
        series_key: str,
        dataset: Dataset | None,
    ) -> dict[str, Any] | None:
        """Return instance/frame display context for a frame wrapper within a series."""
        if dataset is None:
            return None
        if not hasattr(dataset, '_frame_index') or not hasattr(dataset, '_original_dataset'):
            return None

        series_datasets = self.studies.get(study_uid, {}).get(series_key, [])
        if not series_datasets:
            return None

        original_dataset = dataset._original_dataset
        ordered_instances: list[Dataset] = []
        seen_original_ids: set[int] = set()
        for series_dataset in series_datasets:
            series_original = getattr(series_dataset, '_original_dataset', series_dataset)
            series_original_id = id(series_original)
            if series_original_id in seen_original_ids:
                continue
            seen_original_ids.add(series_original_id)
            ordered_instances.append(series_original)

        instance_index = None
        for idx, ordered_instance in enumerate(ordered_instances, start=1):
            if ordered_instance is original_dataset:
                instance_index = idx
                break

        total_frames = get_frame_count(original_dataset)
        if instance_index is None or total_frames <= 1:
            return None

        series_info = self.get_series_multiframe_info(study_uid, series_key)
        if series_info is None:
            frame_type = FrameType.UNKNOWN
        else:
            frame_type = series_info.frame_type

        context: dict[str, Any] = {
            'instance_index': instance_index,
            'total_instances': len(ordered_instances),
            'frame_index': int(dataset._frame_index) + 1,
            'total_frames': total_frames,
            'frame_type': frame_type.value,
        }

        trigger_time_ms = get_frame_trigger_time_ms(original_dataset, int(dataset._frame_index))
        if trigger_time_ms is not None:
            context['trigger_time_ms'] = trigger_time_ms

        nominal_trigger_time_ms = get_frame_nominal_cardiac_trigger_time_ms(
            original_dataset,
            int(dataset._frame_index),
        )
        if nominal_trigger_time_ms is not None:
            context['nominal_cardiac_trigger_time_ms'] = nominal_trigger_time_ms

        if frame_type == FrameType.DIFFUSION:
            diffusion_b_value = get_frame_diffusion_b_value(original_dataset, int(dataset._frame_index))
            if diffusion_b_value is not None:
                context['diffusion_b_value'] = diffusion_b_value

        content_time = get_frame_content_time(original_dataset, int(dataset._frame_index))
        if content_time is not None:
            context['content_time'] = content_time

        return context

    def _sort_slices(self, slice_list: list[tuple[Dataset, str | None]]) -> list[tuple[Dataset, str | None]]:
        """
        Sort slices by InstanceNumber or SliceLocation.
        For multi-frame files, frames are sorted by frame index within the same instance.
        
        Args:
            slice_list: List of (dataset, file_path) tuples
            
        Returns:
            Sorted list of (dataset, file_path) tuples
        """
        def get_sort_key(item: tuple[Dataset, str | None]) -> tuple[float, float]:
            """Get sort key for a slice."""
            dataset, _ = item

            # Primary sort key: InstanceNumber or equivalent
            primary_key = float('inf')

            # Check if this is a frame from a multi-frame file
            if hasattr(dataset, '_frame_index') and hasattr(dataset, '_original_dataset'):
                # This is a frame from a multi-frame file
                original_ds = dataset._original_dataset
                frame_index = dataset._frame_index

                # Get base instance number from original dataset
                instance_num = self._get_tag_value(original_ds, "InstanceNumber")
                if instance_num is not None:
                    try:
                        primary_key = float(instance_num)
                    except (ValueError, TypeError):
                        pass

                # Secondary key: frame index (to sort frames within same instance)
                secondary_key = float(frame_index)
                return (primary_key, secondary_key)
            else:
                # Single-frame file
                # Try InstanceNumber first
                instance_num = self._get_tag_value(dataset, "InstanceNumber")
                if instance_num is not None:
                    try:
                        primary_key = float(instance_num)
                    except (ValueError, TypeError):
                        pass

                # Try SliceLocation
                if primary_key == float('inf'):
                    slice_loc = self._get_tag_value(dataset, "SliceLocation")
                    if slice_loc is not None:
                        try:
                            primary_key = float(slice_loc)
                        except (ValueError, TypeError):
                            pass

                # Try ImagePositionPatient (Z coordinate)
                if primary_key == float('inf'):
                    img_pos = self._get_tag_value(dataset, "ImagePositionPatient")
                    if img_pos and len(img_pos) >= 3:
                        try:
                            primary_key = float(img_pos[2])  # Z coordinate
                        except (ValueError, TypeError, IndexError):
                            pass

                # Secondary key: 0 for single-frame files
                secondary_key = 0.0
                return (primary_key, secondary_key)

        return sorted(slice_list, key=get_sort_key)

    def _get_tag_value(self, dataset: Dataset, tag_name: str, default: Any = None) -> Any:
        """
        Get tag value from dataset.
        
        Args:
            dataset: pydicom Dataset
            tag_name: Tag keyword
            default: Default value if tag not found
            
        Returns:
            Tag value or default
        """
        try:
            if hasattr(dataset, tag_name):
                val = getattr(dataset, tag_name)
                return val if val is not None else default
            return default
        except Exception:
            return default

    def get_studies(self) -> dict[str, dict[str, list[Dataset]]]:
        """
        Get organized studies structure.
        
        Returns:
            Dictionary: {StudyInstanceUID: {composite_series_key: [sorted_datasets]}}
            where composite_series_key is "SeriesInstanceUID_SeriesNumber" or "SeriesInstanceUID"
        """
        return self.studies

    def get_series_list(self, study_uid: str | None = None) -> list[tuple[str, str]]:
        """
        Get list of (study_uid, composite_series_key) pairs.
        
        Args:
            study_uid: Optional study UID to filter by
            
        Returns:
            List of (study_uid, composite_series_key) tuples
            where composite_series_key is "SeriesInstanceUID_SeriesNumber" or "SeriesInstanceUID"
        """
        series_list = []

        if study_uid:
            if study_uid in self.studies:
                for composite_series_key in self.studies[study_uid]:
                    series_list.append((study_uid, composite_series_key))
        else:
            for study_uid, series_dict in self.studies.items():
                for composite_series_key in series_dict:
                    series_list.append((study_uid, composite_series_key))

        return series_list

    def get_slice_count(self, study_uid: str, series_uid: str) -> int:
        """
        Get number of slices in a series.
        
        Args:
            study_uid: Study Instance UID
            series_uid: Composite series key (SeriesInstanceUID_SeriesNumber or SeriesInstanceUID)
            
        Returns:
            Number of slices
        """
        if study_uid in self.studies and series_uid in self.studies[study_uid]:
            return len(self.studies[study_uid][series_uid])
        return 0

    def get_file_path(self, study_uid: str, series_uid: str, instance_number: int) -> str | None:
        """
        Get file path for a specific instance.
        
        Args:
            study_uid: Study Instance UID
            series_uid: Composite series key (SeriesInstanceUID_SeriesNumber or SeriesInstanceUID)
            instance_number: Instance number
            
        Returns:
            File path or None
        """
        return self.file_paths.get((study_uid, series_uid, instance_number))

    def get_presentation_states(self, study_uid: str) -> list[Dataset]:
        """
        Get Presentation State files for a study.
        
        Args:
            study_uid: Study Instance UID
            
        Returns:
            List of Presentation State datasets
        """
        return self.presentation_states.get(study_uid, [])

    def get_key_objects(self, study_uid: str) -> list[Dataset]:
        """
        Get Key Object Selection Document files for a study.
        
        Args:
            study_uid: Study Instance UID
            
        Returns:
            List of Key Object datasets
        """
        return self.key_objects.get(study_uid, [])
