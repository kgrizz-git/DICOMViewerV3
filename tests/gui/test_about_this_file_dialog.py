"""Tests for AboutThisFileDialog update_file_info with synthetic datasets."""

from __future__ import annotations

import gc
import weakref
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from PySide6.QtWidgets import QApplication

from core.series_file_list import (
    FILE_PATH_UNAVAILABLE,
    SeriesFileEntry,
    SeriesFileSource,
    SeriesGeneration,
    make_series_file_source,
    normalize_series_file_path,
)
from gui.dialogs.about_this_file_dialog import AboutThisFileDialog


def _synthetic_dataset() -> Dataset:
    ds = Dataset()
    ds.StudyDescription = "Synthetic Study"
    ds.StudyInstanceUID = "1.2.840.10008.10.20.0.1"
    ds.SeriesDescription = "Synthetic Series"
    ds.SeriesNumber = 4
    ds.SeriesInstanceUID = "1.2.840.10008.10.20.0.2"
    ds.Modality = "CT"
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.Rows = 64
    ds.Columns = 64
    meta = FileMetaDataset()
    meta.TransferSyntaxUID = "1.2.840.10008.1.2.1"
    ds.file_meta = meta
    return ds


@pytest.mark.qt
def test_update_clears_labels_when_dataset_none(qapp) -> None:
    dlg = AboutThisFileDialog()
    dlg.update_file_info(None, None)
    assert dlg.labels["modality"].text() == "—"
    assert dlg.labels["folder_path"].text() == "—"
    assert dlg.labels["filename"].text() == "—"


@pytest.mark.qt
def test_update_populates_path_and_tags(qapp, tmp_path) -> None:
    dlg = AboutThisFileDialog()
    path = tmp_path / "slice.dcm"
    path.write_bytes(b"")  # path only; dialog does not read file bytes
    ds = _synthetic_dataset()
    dlg.update_file_info(ds, str(path))
    assert dlg.labels["folder_path"].text() == str(tmp_path)
    assert dlg.labels["filename"].text() == "slice.dcm"
    assert dlg.labels["modality"].text() == "CT"
    assert dlg.labels["study_description"].text() == "Synthetic Study"
    assert dlg.labels["series_number"].text() == "4"
    assert dlg.labels["rows"].text() == "64"
    assert dlg.labels["columns"].text() == "64"
    assert dlg.labels["number_of_frames"].text() == "1"
    assert "Explicit VR Little Endian" in dlg.labels["transfer_syntax"].text()


@pytest.mark.qt
def test_number_of_frames_uses_tag_when_present(qapp) -> None:
    dlg = AboutThisFileDialog()
    ds = _synthetic_dataset()
    ds.NumberOfFrames = 12
    dlg.update_file_info(ds, None)
    assert dlg.labels["number_of_frames"].text() == "12"


# -- series file list -------------------------------------------------------


def _entry(
    path: str | None,
    *,
    instance: int | None = 1,
    first: int = 0,
    last: int | None = None,
    count: int = 1,
    frame_first: int | None = None,
    frame_last: int | None = None,
) -> SeriesFileEntry:
    last = first if last is None else last
    return SeriesFileEntry(
        key=normalize_series_file_path(path) if path else None,
        path=path,
        display_name=Path(path).name if path else FILE_PATH_UNAVAILABLE,
        instance_number=instance,
        slice_first=first,
        slice_last=last,
        slice_count=count,
        frame_first=frame_first,
        frame_last=frame_last,
    )


# The token holds only a weak reference; these keep the test referents alive so
# generation comparisons behave like production (where current_studies owns them).
_GENERATION_KEEPALIVE: list[Dataset] = []


def _generation(
    entries: list[SeriesFileEntry], *, list_id: int | None = None
) -> SeriesGeneration:
    member = Dataset()
    _GENERATION_KEEPALIVE.append(member)
    return SeriesGeneration(
        count=sum(entry.slice_count for entry in entries),
        list_id=id(entries) if list_id is None else list_id,
        first_dataset=weakref.ref(member),
    )


def _source(
    entries: list[SeriesFileEntry],
    *,
    series_id: tuple[str, str, int] | None = None,
    provider: MagicMock | None = None,
    dataset_count: Callable[[], int] | None = None,
    generation: SeriesGeneration | None = None,
) -> tuple[SeriesFileSource, MagicMock]:
    if provider is None:
        provider = MagicMock(return_value=entries)
    total = sum(entry.slice_count for entry in entries)
    if series_id is None:
        series_id = ("study", "series", total)
    if dataset_count is None:
        dataset_count = lambda: total  # noqa: E731 - fixed snapshot for these tests
    gen = _generation(entries) if generation is None else generation
    return (
        SeriesFileSource(
            series_id=series_id,
            entries=provider,
            dataset_count=dataset_count,
            generation=lambda: gen,
        ),
        provider,
    )


def _three_files(paths: list[str]) -> list[SeriesFileEntry]:
    return [_entry(path, first=index) for index, path in enumerate(paths)]


@pytest.mark.qt
def test_files_section_hidden_without_source(qapp) -> None:
    dlg = AboutThisFileDialog()

    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm")

    assert dlg.files_header_widget.isHidden()
    assert dlg.files_tree.isHidden()
    assert dlg.files_toggle.text() == "Files in this Series"


@pytest.mark.qt
def test_files_section_collapsed_does_not_call_provider(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = _three_files(["/data/a.dcm", "/data/b.dcm", "/data/c.dcm"])
    source, provider = _source(entries)

    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm", series_file_source=source)

    assert not dlg.files_header_widget.isHidden()
    assert dlg.files_tree.isHidden()
    assert dlg.files_toggle.text() == "Files in this Series (3 images)"
    provider.assert_not_called()


@pytest.mark.qt
def test_expand_lists_files_and_marks_active_row(qapp) -> None:
    dlg = AboutThisFileDialog()
    paths = ["/data/a.dcm", "/data/b.dcm", "/data/c.dcm"]
    source, provider = _source(_three_files(paths))

    dlg.update_file_info(_synthetic_dataset(), paths[1], series_file_source=source)
    dlg.files_toggle.setChecked(True)

    provider.assert_called_once()
    assert not dlg.files_tree.isHidden()
    assert dlg.files_tree.topLevelItemCount() == 3
    assert dlg.files_toggle.text() == "Files in this Series (3 files)"
    file_cells = [dlg.files_tree.topLevelItem(i).text(2) for i in range(3)]
    assert file_cells == ["a.dcm", "b.dcm", "c.dcm"]
    assert [dlg.files_tree.topLevelItem(i).text(0) for i in range(3)] == ["", "●", ""]
    assert (
        dlg.files_tree.topLevelItem(1).toolTip(2)
        == '<qt><span style="white-space:pre-wrap;">/data/b.dcm</span></qt>'
    )
    assert dlg.copy_files_button.isEnabled()


@pytest.mark.qt
def test_multiframe_header_and_columns(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = [
        _entry(
            "/data/mf.dcm", first=0, last=11, count=12, frame_first=0, frame_last=11
        ),
        _entry("/data/next.dcm", first=12),
    ]
    source, _provider = _source(entries)

    dlg.update_file_info(
        _synthetic_dataset(), "/data/mf.dcm", series_file_source=source
    )
    dlg.files_toggle.setChecked(True)

    assert dlg.files_toggle.text() == "Files in this Series (2 files, 13 images)"
    assert dlg.files_tree.topLevelItem(0).text(1) == "1–12"
    assert dlg.files_tree.topLevelItem(0).text(4) == "12"
    assert dlg.files_tree.topLevelItem(0).text(3) == "1"
    assert dlg.files_tree.topLevelItem(1).text(1) == "13"
    assert dlg.files_tree.topLevelItem(1).text(4) == "—"


@pytest.mark.qt
def test_non_contiguous_slice_cell_shows_count(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = [_entry("/data/interleaved.dcm", first=2, last=10, count=3)]
    source, _provider = _source(entries)

    dlg.update_file_info(
        _synthetic_dataset(), "/data/interleaved.dcm", series_file_source=source
    )
    dlg.files_toggle.setChecked(True)

    assert dlg.files_tree.topLevelItem(0).text(1) == "3–11 (3)"


@pytest.mark.qt
def test_slice_change_keeps_rows_and_moves_marker(qapp) -> None:
    dlg = AboutThisFileDialog()
    paths = ["/data/a.dcm", "/data/b.dcm", "/data/c.dcm"]
    shared_generation = _generation(_three_files(paths))
    source, provider = _source(_three_files(paths), generation=shared_generation)
    # Production rebuilds the source on every slice update; the generation stays.
    next_source = SeriesFileSource(
        series_id=source.series_id,
        entries=provider,
        dataset_count=source.dataset_count,
        generation=lambda: shared_generation,
    )

    dlg.update_file_info(_synthetic_dataset(), paths[0], series_file_source=source)
    dlg.files_toggle.setChecked(True)
    dlg.update_file_info(_synthetic_dataset(), paths[2], series_file_source=next_source)

    provider.assert_called_once()
    assert dlg.files_tree.topLevelItemCount() == 3
    assert [dlg.files_tree.topLevelItem(i).text(0) for i in range(3)] == ["", "", "●"]


@pytest.mark.qt
def test_same_count_reload_with_a_new_series_list_rebuilds(qapp) -> None:
    """A close/reopen with the same UIDs and count must not reuse stale rows."""
    dlg = AboutThisFileDialog()
    old_entries = _three_files(["/old/a.dcm", "/old/b.dcm"])
    new_entries = _three_files(["/new/x.dcm", "/new/y.dcm"])
    old_provider = MagicMock(return_value=old_entries)
    new_provider = MagicMock(return_value=new_entries)
    old_generation = _generation(old_entries)
    new_generation = _generation(new_entries)
    old_source = SeriesFileSource(
        series_id=("study", "series", 2),
        entries=old_provider,
        dataset_count=lambda: 2,
        generation=lambda: old_generation,
    )
    new_source = SeriesFileSource(
        series_id=("study", "series", 2),
        entries=new_provider,
        dataset_count=lambda: 2,
        generation=lambda: new_generation,
    )

    dlg.update_file_info(
        _synthetic_dataset(), "/old/a.dcm", series_file_source=old_source
    )
    dlg.files_toggle.setChecked(True)
    assert dlg.files_tree.topLevelItem(0).text(2) == "a.dcm"

    dlg.update_file_info(
        _synthetic_dataset(), "/new/x.dcm", series_file_source=new_source
    )

    new_provider.assert_called_once()
    assert [dlg.files_tree.topLevelItem(i).text(2) for i in range(2)] == [
        "x.dcm",
        "y.dcm",
    ]
    assert [dlg.files_tree.topLevelItem(i).text(0) for i in range(2)] == ["●", ""]
    assert dlg.files_toggle.text() == "Files in this Series (2 files)"


@pytest.mark.qt
def test_new_series_id_rebuilds_the_list(qapp) -> None:
    dlg = AboutThisFileDialog()
    first, first_provider = _source(_three_files(["/data/a.dcm", "/data/b.dcm"]))
    second, second_provider = _source(
        [_entry("/other/x.dcm")], series_id=("study", "other", 1)
    )

    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm", series_file_source=first)
    dlg.files_toggle.setChecked(True)
    dlg.update_file_info(
        _synthetic_dataset(), "/other/x.dcm", series_file_source=second
    )

    first_provider.assert_called_once()
    second_provider.assert_called_once()
    assert dlg.files_tree.topLevelItemCount() == 1
    assert dlg.files_tree.topLevelItem(0).text(2) == "x.dcm"
    assert dlg.files_tree.topLevelItem(0).text(0) == "●"


@pytest.mark.qt
def test_dataset_none_clears_files_section(qapp) -> None:
    dlg = AboutThisFileDialog()
    source, _provider = _source(_three_files(["/data/a.dcm"]))
    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm", series_file_source=source)
    dlg.files_toggle.setChecked(True)

    dlg.update_file_info(None, None)

    assert dlg.files_header_widget.isHidden()
    assert dlg.files_tree.isHidden()
    assert dlg.files_toggle.isChecked() is False
    assert dlg.files_tree.topLevelItemCount() == 0


@pytest.mark.qt
def test_pathless_aggregate_row_is_single(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = [
        _entry("/data/a.dcm", first=0),
        _entry(None, instance=None, first=1, last=3, count=3),
    ]
    source, _provider = _source(entries)

    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm", series_file_source=source)
    dlg.files_toggle.setChecked(True)

    assert dlg.files_tree.topLevelItemCount() == 2
    aggregate = dlg.files_tree.topLevelItem(1)
    assert aggregate.text(2) == FILE_PATH_UNAVAILABLE
    assert aggregate.text(3) == "—"
    assert aggregate.text(4) == "—"
    assert aggregate.text(1) == "2–4"
    assert dlg.files_toggle.text() == "Files in this Series (1 file, 4 images)"


@pytest.mark.qt
def test_copy_list_copies_paths_in_display_order(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = [
        _entry("/data/a.dcm", first=0),
        _entry(None, instance=None, first=1, count=1),
        _entry("/data/b.dcm", first=2),
    ]
    source, _provider = _source(entries)

    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm", series_file_source=source)
    dlg.files_toggle.setChecked(True)
    dlg.copy_files_button.click()

    assert QApplication.clipboard().text() == "/data/a.dcm\n/data/b.dcm"


@pytest.mark.qt
def test_large_series_populates_once(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = [
        _entry(f"/data/file{index:05d}.dcm", first=index) for index in range(2000)
    ]
    source, provider = _source(entries)

    dlg.update_file_info(
        _synthetic_dataset(), entries[0].path, series_file_source=source
    )
    dlg.files_toggle.setChecked(True)

    provider.assert_called_once()
    assert dlg.files_tree.topLevelItemCount() == 2000
    assert dlg.files_tree.topLevelItem(1999).text(2) == "file01999.dcm"


@pytest.mark.qt
def test_mpr_view_shows_list_without_active_marker(qapp) -> None:
    dlg = AboutThisFileDialog()
    paths = ["/data/a.dcm", "/data/b.dcm", "/data/c.dcm"]
    source, _provider = _source(_three_files(paths))

    dlg.update_file_info(
        _synthetic_dataset(),
        paths[0],
        series_file_source=source,
        mark_active_file=False,
    )
    dlg.files_toggle.setChecked(True)

    assert dlg.files_tree.topLevelItemCount() == 3
    assert [dlg.files_tree.topLevelItem(i).text(0) for i in range(3)] == ["", "", ""]

    # Returning to a native view restores the marker.
    dlg.update_file_info(_synthetic_dataset(), paths[1], series_file_source=source)
    assert [dlg.files_tree.topLevelItem(i).text(0) for i in range(3)] == ["", "●", ""]


@pytest.mark.qt
def test_refresh_file_list_picks_up_appended_files(qapp) -> None:
    dlg = AboutThisFileDialog()
    initial = _three_files(["/data/a.dcm", "/data/b.dcm"])
    grown = [*initial, _entry("/data/c.dcm", first=2, instance=3)]
    provider = MagicMock(side_effect=[initial, grown])
    gen = _generation(initial)
    source = SeriesFileSource(
        series_id=("study", "series", 2),
        entries=provider,
        dataset_count=lambda: 3,
        generation=lambda: gen,
    )

    dlg.update_file_info(_synthetic_dataset(), "/data/b.dcm", series_file_source=source)
    dlg.files_toggle.setChecked(True)
    assert dlg.files_tree.topLevelItemCount() == 2
    assert dlg.files_toggle.text() == "Files in this Series (2 files)"

    dlg.invalidate_file_list([("study", "series")])

    assert provider.call_count == 2
    assert dlg.files_tree.topLevelItemCount() == 3
    assert dlg.files_toggle.text() == "Files in this Series (3 files)"
    assert dlg.files_tree.topLevelItem(2).text(2) == "c.dcm"
    assert [dlg.files_tree.topLevelItem(i).text(0) for i in range(3)] == ["", "●", ""]
    dlg.copy_files_button.click()
    assert QApplication.clipboard().text() == "/data/a.dcm\n/data/b.dcm\n/data/c.dcm"


@pytest.mark.qt
def test_append_keeps_collapsed_list_lazy(qapp) -> None:
    dlg = AboutThisFileDialog()
    initial = _three_files(["/data/a.dcm", "/data/b.dcm"])
    grown = [*initial, _entry("/data/c.dcm", first=2, instance=3)]
    provider = MagicMock(return_value=grown)
    gen = _generation(initial)
    source = SeriesFileSource(
        series_id=("study", "series", 2),
        entries=provider,
        dataset_count=lambda: 3,
        generation=lambda: gen,
    )

    dlg.update_file_info(_synthetic_dataset(), "/data/a.dcm", series_file_source=source)
    assert dlg.files_toggle.text() == "Files in this Series (2 images)"

    dlg.invalidate_file_list([("study", "series")])

    provider.assert_not_called()
    assert dlg.files_toggle.text() == "Files in this Series (3 images)"
    assert dlg.files_tree.topLevelItemCount() == 0

    dlg.files_toggle.setChecked(True)
    provider.assert_called_once()
    assert dlg.files_tree.topLevelItemCount() == 3
    assert dlg.files_toggle.text() == "Files in this Series (3 files)"


@pytest.mark.qt
def test_append_to_another_series_leaves_this_list_alone(qapp) -> None:
    dlg = AboutThisFileDialog()
    entries = _three_files(["/data/a.dcm", "/data/b.dcm", "/data/c.dcm"])
    source, provider = _source(entries)

    dlg.update_file_info(_synthetic_dataset(), "/data/b.dcm", series_file_source=source)
    dlg.files_toggle.setChecked(True)
    provider.assert_called_once()

    dlg.invalidate_file_list([("study", "other-series")])

    provider.assert_called_once()
    assert dlg.files_tree.topLevelItemCount() == 3
    assert dlg.files_toggle.text() == "Files in this Series (3 files)"


@pytest.mark.qt
def test_dialog_and_source_do_not_retain_the_series(qapp) -> None:
    """The generation token must not keep datasets (pixel data) alive."""
    dataset = Dataset()
    app = SimpleNamespace(
        current_studies={"study": {"series": [dataset]}},
        dicom_organizer=SimpleNamespace(file_paths={}),
    )
    source = make_series_file_source(app, "study", "series")
    assert source is not None
    dataset_ref = weakref.ref(dataset)

    dlg = AboutThisFileDialog()
    dlg.update_file_info(None, "/data/a.dcm", series_file_source=source)
    dlg.files_toggle.setChecked(True)
    app.current_studies = {}
    del dataset, source
    gc.collect()

    assert dataset_ref() is None
