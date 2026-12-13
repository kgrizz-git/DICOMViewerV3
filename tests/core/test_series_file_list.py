"""Tests for core.series_file_list: per-file entries for a loaded series."""

from __future__ import annotations

import gc
import weakref
from types import SimpleNamespace

from pydicom.dataset import Dataset

from core.dicom_organizer import DICOMOrganizer
from core.series_file_list import (
    FILE_PATH_UNAVAILABLE,
    SeriesGeneration,
    build_series_file_entries,
    make_series_file_source,
    normalize_series_file_path,
)

STUDY = "1.2.3"
SERIES = "1.2.3.4"


def _dataset(instance: int, *, frames: int | None = None) -> Dataset:
    ds = Dataset()
    ds.StudyInstanceUID = STUDY
    ds.SeriesInstanceUID = SERIES
    ds.SeriesNumber = 1
    ds.InstanceNumber = instance
    if frames is not None:
        ds.NumberOfFrames = frames
    return ds


def _organized(
    datasets: list[Dataset], paths: list[str]
) -> tuple[DICOMOrganizer, str, list[Dataset]]:
    organizer = DICOMOrganizer()
    studies = organizer.organize(datasets, paths)
    series_key = next(iter(studies[STUDY]))
    return organizer, series_key, studies[STUDY][series_key]


def test_entries_follow_organizer_display_order_and_paths() -> None:
    organizer, series_key, datasets = _organized(
        [_dataset(3), _dataset(1, frames=3), _dataset(2)],
        ["/data/c.dcm", "/data/a.dcm", "/data/b.dcm"],
    )

    entries = build_series_file_entries(
        datasets, organizer.file_paths, STUDY, series_key
    )

    assert [entry.path for entry in entries] == [
        "/data/a.dcm",
        "/data/b.dcm",
        "/data/c.dcm",
    ]
    assert [entry.slice_first for entry in entries] == [0, 3, 4]
    assert sum(entry.slice_count for entry in entries) == len(datasets)
    # Parity with the organizer's own (duplicated) instance-key convention.
    mapped = {
        path
        for (study, _series, _key), path in organizer.file_paths.items()
        if study == STUDY
    }
    assert {entry.path for entry in entries} == mapped


def test_multi_frame_file_is_one_entry_with_frame_range() -> None:
    organizer, series_key, datasets = _organized(
        [_dataset(1, frames=3), _dataset(2)], ["/data/mf.dcm", "/data/next.dcm"]
    )

    entries = build_series_file_entries(
        datasets, organizer.file_paths, STUDY, series_key
    )

    assert len(entries) == 2
    multi = entries[0]
    assert multi.path == "/data/mf.dcm"
    assert multi.slice_first == 0
    assert multi.slice_last == 2
    assert multi.slice_count == 3
    assert multi.frame_first == 0
    assert multi.frame_last == 2
    assert multi.instance_number == 1
    assert entries[1].frame_first is None


def test_dataset_filename_wins_over_organizer_mapping() -> None:
    dataset = _dataset(1)
    dataset.filename = "/own/one.dcm"

    entries = build_series_file_entries(
        [dataset], {(STUDY, SERIES, 1): "/mapped/one.dcm"}, STUDY, SERIES
    )

    assert [entry.path for entry in entries] == ["/own/one.dcm"]


def test_unresolved_datasets_aggregate_into_one_row() -> None:
    datasets = [
        SimpleNamespace(InstanceNumber=1),
        SimpleNamespace(InstanceNumber=2),
    ]

    entries = build_series_file_entries(datasets, {}, STUDY, SERIES)

    assert len(entries) == 1
    row = entries[0]
    assert row.path is None
    assert row.key is None
    assert row.display_name == FILE_PATH_UNAVAILABLE
    assert row.instance_number is None
    assert (row.slice_first, row.slice_last, row.slice_count) == (0, 1, 2)
    assert row.frame_first is None
    assert row.frame_last is None


def test_normalized_key_groups_relative_and_absolute_spellings() -> None:
    datasets = [
        SimpleNamespace(InstanceNumber=1, filename="/data/./a.dcm"),
        SimpleNamespace(InstanceNumber=2, filename="/data/a.dcm"),
    ]

    entries = build_series_file_entries(datasets, {}, STUDY, SERIES)

    assert len(entries) == 1
    assert entries[0].slice_count == 2
    assert entries[0].key == normalize_series_file_path("/data/a.dcm")


def test_non_contiguous_file_keeps_honest_span_and_distinct_count() -> None:
    original = SimpleNamespace(InstanceNumber=1, filename="/data/mf.dcm")
    frames = [
        SimpleNamespace(
            _frame_index=index, _original_dataset=original, filename="/data/mf.dcm"
        )
        for index in range(2)
    ]
    single = SimpleNamespace(InstanceNumber=1, filename="/data/single.dcm")

    entries = build_series_file_entries(
        [frames[0], single, frames[1]], {}, STUDY, SERIES
    )

    assert [entry.path for entry in entries] == ["/data/mf.dcm", "/data/single.dcm"]
    multi = entries[0]
    assert (multi.slice_first, multi.slice_last, multi.slice_count) == (0, 2, 2)
    assert (multi.frame_first, multi.frame_last) == (0, 1)
    interleaved = entries[1]
    assert (interleaved.slice_first, interleaved.slice_last) == (1, 1)
    assert interleaved.slice_count == 1


def test_make_series_file_source_is_lazy_and_none_when_missing() -> None:
    dataset = Dataset()
    dataset.filename = "/data/a.dcm"
    dataset.InstanceNumber = 1
    app = SimpleNamespace(
        current_studies={STUDY: {SERIES: [dataset]}},
        dicom_organizer=SimpleNamespace(file_paths={}),
    )

    source = make_series_file_source(app, STUDY, SERIES)

    assert source is not None
    assert source.series_id == (STUDY, SERIES, 1)
    generation = source.generation()
    assert generation is not None
    assert generation.count == 1
    assert generation.first_dataset is not None
    assert generation.first_dataset() is dataset
    assert source.dataset_count() == 1
    assert [entry.path for entry in source.entries()] == ["/data/a.dcm"]
    assert make_series_file_source(app, "", SERIES) is None
    assert make_series_file_source(app, STUDY, "") is None
    assert make_series_file_source(app, STUDY, "missing") is None

    app.current_studies = {}
    assert source.entries() == []
    assert source.dataset_count() == 0
    assert source.generation() is None


def test_generation_matches_only_the_same_live_list() -> None:
    first = [Dataset()]
    second = [Dataset()]
    base = SeriesGeneration(
        count=1, list_id=id(first), first_dataset=weakref.ref(first[0])
    )
    same = SeriesGeneration(
        count=1, list_id=id(first), first_dataset=weakref.ref(first[0])
    )
    other_list = SeriesGeneration(
        count=1, list_id=id(second), first_dataset=weakref.ref(second[0])
    )
    other_member = SeriesGeneration(
        count=1, list_id=id(first), first_dataset=weakref.ref(second[0])
    )
    longer = SeriesGeneration(
        count=2, list_id=id(first), first_dataset=weakref.ref(first[0])
    )

    assert base.matches(same)
    assert not base.matches(other_list)
    assert not base.matches(other_member)
    assert not base.matches(longer)
    assert not base.matches(None)
    # A generation without a live-member proof never matches, even itself.
    weak = SeriesGeneration(0, 7, None)
    assert not weak.matches(SeriesGeneration(0, 7, None))
    assert not weak.matches(weak)

    referent = weakref.ref(first[0])
    del first
    gc.collect()
    dead = SeriesGeneration(count=1, list_id=base.list_id, first_dataset=referent)
    assert referent() is None
    assert not base.matches(dead)
    assert not dead.matches(base)


def test_source_generation_does_not_retain_datasets() -> None:
    dataset = Dataset()
    app = SimpleNamespace(
        current_studies={STUDY: {SERIES: [dataset]}},
        dicom_organizer=SimpleNamespace(file_paths={}),
    )
    source = make_series_file_source(app, STUDY, SERIES)
    assert source is not None
    generation = source.generation()
    assert generation is not None

    dataset_ref = weakref.ref(dataset)
    app.current_studies = {}
    del dataset
    gc.collect()

    assert dataset_ref() is None
    assert generation.first_dataset is not None
    assert generation.first_dataset() is None
