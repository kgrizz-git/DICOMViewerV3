"""Index a real folder end to end: real ``dcmread``, real encrypted store.

``tests/test_index_folder_thread.py`` mocks ``dcmread``, which hid that every
read failed (``defer_size="all"`` is invalid), so "Index folder" added nothing.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from core.study_index.index_folder_thread import StudyIndexFolderThread

pytest.importorskip("sqlcipher3")

from core.study_index.sqlcipher_store import StudyIndexStore

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dicom_decoder"


def test_adding_a_folder_indexes_its_dicom_files_only(qapp, tmp_path: Path) -> None:
    _ = qapp
    folder = tmp_path / "studies" / "nested"
    folder.mkdir(parents=True)
    dicom = sorted(FIXTURES.glob("*.dcm"))
    for source in dicom:
        shutil.copy2(source, folder / source.name)
    (folder / "notes.txt").write_text("not a DICOM file", encoding="utf-8")
    (folder / ".DS_Store").write_bytes(b"\0\0\0\1Bud1")
    db_path = str(tmp_path / "index.sqlite")

    outcome: list[object] = []
    thread = StudyIndexFolderThread(
        root_dir=str(tmp_path / "studies"),
        db_path=db_path,
        passphrase="synthetic-test-passphrase",
        should_cancel=lambda: False,
    )
    thread.finished_ok.connect(outcome.append)
    thread.failed.connect(lambda message: outcome.append(f"failed:{message}"))
    thread.run()  # synchronous: exercise the work, not the threading

    assert outcome == [len(dicom)]
    store = StudyIndexStore(db_path, "synthetic-test-passphrase")
    assert store.row_count() == len(dicom)
    indexed = {Path(row["file_path"]).name for row in store.iter_all_entries()}
    assert indexed == {source.name for source in dicom}
