"""
Unit tests for ``core.study_index.index_folder_thread.StudyIndexFolderThread``.

Mocks ``pydicom.dcmread``, ``StudyIndexStore``, and ``os.walk`` to exercise the
success, cancel, and failure signal paths without touching disk or SQLCipher.
"""

from __future__ import annotations

import contextlib
import logging
import os
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QEventLoop, QTimer

from core.study_index.index_folder_thread import StudyIndexFolderThread

pytestmark = pytest.mark.qt


def _run(thread: StudyIndexFolderThread, _qapp) -> str:
    """Run the thread and return which terminal signal fired ('ok'/'failed'/'').

    Use a local ``QEventLoop`` rather than the session ``qapp.exec()``. The
    session application can be in a quit/close state after earlier tests in the
    same xdist worker (observed on the Windows offscreen runner), which made
    ``qapp.exec()`` return immediately before the worker's queued terminal
    signal was delivered. The fixture is still requested by callers so the
    process-wide QApplication exists.
    """
    outcome: dict[str, str] = {"signal": ""}
    loop = QEventLoop()
    quit_loop = loop.quit

    def _on_ok(n: int) -> None:
        outcome["signal"] = "ok"
        quit_loop()

    def _on_fail(msg: str) -> None:
        outcome["signal"] = "failed"
        quit_loop()

    thread.finished_ok.connect(_on_ok)
    thread.failed.connect(_on_fail)
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(quit_loop)
    try:
        thread.start()
        timer.start(5000)
        loop.exec()
        assert thread.wait(5000), "indexing thread did not finish within five seconds"
    finally:
        # A terminal signal ends the loop long before five seconds elapse, so
        # the watchdog is still armed here. Returning without stopping it is
        # harmless when this helper succeeds -- the unparented timer is
        # destroyed on return and Qt stops it. It is not harmless when the
        # helper raises: pytest retains the traceback, which retains this
        # frame, which keeps the timer alive and armed. It would then fire
        # ``quit_loop()`` into a later test, because ``loop`` is retained by
        # the frame.
        timer.stop()
        # Never let cleanup raise: PySide6 raises if a slot is not connected,
        # and an exception here would replace the assertion above.
        for signal, slot in (
            (timer.timeout, quit_loop),
            (thread.finished_ok, _on_ok),
            (thread.failed, _on_fail),
        ):
            with contextlib.suppress(RuntimeError, TypeError):
                signal.disconnect(slot)
    return outcome["signal"]


def _make_thread(cancel_predicate=lambda: False):
    return StudyIndexFolderThread(
        root_dir="/data/studies",
        db_path="/data/idx.sqlite",
        passphrase="secret",
        should_cancel=cancel_predicate,
    )


class TestStudyIndexFolderThread:
    def test_indexes_files_and_emits_finished(self, qapp):
        walk_paths = [("/data/studies", [], ["a.dcm", "b.dcm"])]
        thread = _make_thread()
        fake_ds = MagicMock()
        fake_ds.filename = "/data/studies/a.dcm"
        captured_rows: list[dict] = []
        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            return_value=fake_ds,
        ) as dcmread, patch(
            "core.study_index.index_folder_thread.StudyIndexStore"
        ) as store_cls, patch(
            "core.study_index.index_folder_thread.dataset_to_index_row",
            side_effect=lambda ds, **kw: captured_rows.append(kw) or {"file_path": kw["file_path"]},
        ) as to_row:
            store = store_cls.return_value
            signal = _run(thread, qapp)
        assert signal == "ok"
        assert dcmread.call_count == 2
        # Delegation: each file is converted via dataset_to_index_row with the
        # file_path fallback and the configured study root.
        assert to_row.call_count == 2
        assert captured_rows[0]["study_root_path"] == os.path.abspath("/data/studies")
        store.init_schema.assert_called_once()
        store.upsert_rows.assert_called_once()
        rows = store.upsert_rows.call_args.args[0]
        assert len(rows) == 2

    def test_cancel_early_emits_failed(self, qapp):
        walk_paths = [("/data/studies", [], ["a.dcm"])]
        cancel = {"flag": True}
        thread = _make_thread(cancel_predicate=lambda: cancel["flag"])
        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread"
        ) as dcmread, patch(
            "core.study_index.index_folder_thread.StudyIndexStore"
        ) as store_cls:
            signal = _run(thread, qapp)
        assert signal == "failed"
        dcmread.assert_not_called()
        store_cls.assert_not_called()

    def test_cancel_before_first_read_emits_failed(self, qapp):
        # should_cancel is checked once before the path loop and again before each
        # read, so cancellation always precedes reads; with 2 files the second
        # check (call #2) cancels before any dcmread occurs.
        walk_paths = [("/data/studies", [], ["a.dcm", "b.dcm"])]
        calls = {"n": 0}

        def cancel_predicate() -> bool:
            calls["n"] += 1
            return calls["n"] >= 2

        thread = _make_thread(cancel_predicate=cancel_predicate)
        fake_ds = MagicMock()
        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            return_value=fake_ds,
        ) as dcmread, patch("core.study_index.index_folder_thread.StudyIndexStore") as store_cls:
            signal = _run(thread, qapp)
        assert signal == "failed"
        assert dcmread.call_count == 0
        store_cls.assert_not_called()

    def test_read_errors_skipped(self, qapp):
        walk_paths = [("/data/studies", [], ["good.dcm", "bad.dcm"])]
        thread = _make_thread()
        good = MagicMock()
        good.filename = "/data/studies/good.dcm"

        def _dcmread(path, **kwargs):
            if "bad" in path:
                raise ValueError("unreadable")
            return good

        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            side_effect=_dcmread,
        ), patch("core.study_index.index_folder_thread.StudyIndexStore") as store_cls:
            signal = _run(thread, qapp)
        assert signal == "ok"
        rows = store_cls.return_value.upsert_rows.call_args.args[0]
        assert len(rows) == 1

    def test_row_conversion_errors_skipped(self, qapp):
        walk_paths = [("/data/studies", [], ["good.dcm", "bad.dcm"])]
        thread = _make_thread()

        def _make_ds(path, **_kwargs):
            ds = MagicMock()
            ds.filename = path
            return ds

        def _to_row(ds, **kwargs):
            if "bad" in kwargs["file_path"]:
                raise ValueError("malformed metadata")
            return {"file_path": kwargs["file_path"]}

        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            side_effect=_make_ds,
        ), patch(
            "core.study_index.index_folder_thread.dataset_to_index_row",
            side_effect=_to_row,
        ), patch("core.study_index.index_folder_thread.StudyIndexStore") as store_cls:
            signal = _run(thread, qapp)
        assert signal == "ok"
        rows = store_cls.return_value.upsert_rows.call_args.args[0]
        assert rows == [{"file_path": os.path.join("/data/studies", "good.dcm")}]

    def test_skipped_files_log_aggregate_counts_without_paths(self, qapp, caplog):
        caplog.set_level(logging.INFO, logger="core.study_index.index_folder_thread")
        walk_paths = [
            (
                "/data/studies",
                [],
                [
                    "good.dcm",
                    "bad_read.dcm",
                    "not_dicom.txt",
                    "bad_convert.dcm",
                    "bad_uid.dcm",
                ],
            )
        ]
        thread = _make_thread()
        good_path = os.path.join("/data/studies", "good.dcm")
        good = MagicMock()
        good.filename = good_path
        missing = MagicMock()
        missing.filename = "/data/studies/not_dicom.txt"
        missing.StudyInstanceUID = ""
        missing.SOPInstanceUID = ""
        convert = MagicMock()
        convert.filename = "/data/studies/bad_convert.dcm"

        class _BadUidDataset:
            filename = "/data/studies/bad_uid.dcm"

            @property
            def StudyInstanceUID(self):
                raise ValueError("malformed raw UID element")

        def _dcmread(path, **_kwargs):
            if path.endswith("bad_read.dcm"):
                raise OSError("unreadable")
            if path.endswith("not_dicom.txt"):
                return missing
            if path.endswith("bad_convert.dcm"):
                return convert
            if path.endswith("bad_uid.dcm"):
                return _BadUidDataset()
            return good

        def _to_row(ds, **kwargs):
            if kwargs["file_path"].endswith("bad_convert.dcm"):
                raise ValueError("bad metadata")
            return {"file_path": kwargs["file_path"]}

        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            side_effect=_dcmread,
        ), patch(
            "core.study_index.index_folder_thread.dataset_to_index_row",
            side_effect=_to_row,
        ), patch("core.study_index.index_folder_thread.StudyIndexStore") as store_cls:
            signal = _run(thread, qapp)
        assert signal == "ok"
        rows = store_cls.return_value.upsert_rows.call_args.args[0]
        assert rows == [{"file_path": good_path}]
        records = [
            record
            for record in caplog.records
            if record.name == "core.study_index.index_folder_thread"
            and record.getMessage().startswith("Folder indexing skipped")
        ]
        assert len(records) == 1
        message = records[0].getMessage()
        assert "skipped 4 of 5 file(s)" in message
        assert "read_errors=1" in message
        assert "missing_uids=1" in message
        assert "conversion_errors=2" in message
        assert "/data/studies" not in message
        assert "good.dcm" not in message
        assert "not_dicom.txt" not in message
        assert "bad_convert.dcm" not in message
        assert "bad_uid.dcm" not in message

    def test_store_constructor_receives_db_and_passphrase(self, qapp):
        walk_paths = [("/data/studies", [], ["a.dcm"])]
        thread = _make_thread()
        fake_ds = MagicMock()
        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            return_value=fake_ds,
        ), patch("core.study_index.index_folder_thread.StudyIndexStore") as store_cls:
            assert _run(thread, qapp) == "ok"
        assert store_cls.call_args.args[0] == "/data/idx.sqlite"
        assert store_cls.call_args.args[1] == "secret"

    def test_unexpected_store_error_emits_failed(self, qapp):
        walk_paths = [("/data/studies", [], ["a.dcm"])]
        thread = _make_thread()
        fake_ds = MagicMock()
        with patch("core.study_index.index_folder_thread.os.walk", return_value=walk_paths), patch(
            "core.study_index.index_folder_thread.pydicom.dcmread",
            return_value=fake_ds,
        ), patch(
            "core.study_index.index_folder_thread.StudyIndexStore"
        ) as store_cls:
            store_cls.return_value.upsert_rows.side_effect = RuntimeError("db down")
            signal = _run(thread, qapp)
        assert signal == "failed"
