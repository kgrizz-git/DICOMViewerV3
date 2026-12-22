"""
Background thread: crawl a folder tree and index DICOM headers into the study index.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Any

import pydicom
from PySide6.QtCore import QThread, Signal

from core.study_index.metadata_extract import dataset_to_index_row
from core.study_index.sqlcipher_store import StudyIndexStore
from utils.log_sanitizer import sanitized_format_exc

_logger = logging.getLogger(__name__)


class StudyIndexFolderThread(QThread):
    """Index ``root_dir`` recursively using metadata-only reads."""

    progress = Signal(int, int, str)  # current, total (estimate), path snippet
    finished_ok = Signal(int)  # rows written
    failed = Signal(str)

    def __init__(
        self,
        root_dir: str,
        db_path: str,
        passphrase: str,
        should_cancel: Callable[[], bool],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._root_dir = os.path.abspath(root_dir)
        self._db_path = db_path
        self._passphrase = passphrase
        self._should_cancel = should_cancel

    def _extract_index_row(
        self, path: str
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Read one file's header and convert it, returning a skip reason on failure."""
        try:
            # Header only. (``defer_size="all"`` is not a valid size and made
            # every read fail, so nothing was ever indexed.)
            ds = pydicom.dcmread(path, stop_before_pixels=True, force=True)
        except Exception:
            return None, "read"
        # ``force=True`` "reads" any file; skip ones that are not DICOM
        # instances (text files, .DS_Store, DICOMDIR and similar). Lazy
        # raw-element conversion can raise on attribute access; treat that
        # like other metadata conversion failures.
        try:
            has_instance_uids = bool(
                getattr(ds, "StudyInstanceUID", None)
                and getattr(ds, "SOPInstanceUID", None)
            )
        except Exception:
            return None, "conversion"
        if not has_instance_uids:
            return None, "missing_uid"
        fp = getattr(ds, "filename", None) or path
        try:
            row = dataset_to_index_row(
                ds, file_path=fp, study_root_path=self._root_dir
            )
        except Exception:
            return None, "conversion"
        return row, None

    def run(self) -> None:
        try:
            paths: list[str] = []
            for dirpath, _dirnames, filenames in os.walk(self._root_dir):
                if self._should_cancel():
                    self.failed.emit("Cancelled")
                    return
                for name in filenames:
                    paths.append(os.path.join(dirpath, name))
            total = max(len(paths), 1)
            rows: list[dict[str, Any]] = []
            read_errors = 0
            missing_uids = 0
            conversion_errors = 0
            for i, path in enumerate(paths):
                if self._should_cancel():
                    self.failed.emit("Cancelled")
                    return
                if i % 20 == 0:
                    self.progress.emit(i + 1, total, os.path.basename(path) or path)
                row, skip_reason = self._extract_index_row(path)
                if row is not None:
                    rows.append(row)
                elif skip_reason == "read":
                    read_errors += 1
                elif skip_reason == "missing_uid":
                    missing_uids += 1
                elif skip_reason == "conversion":
                    conversion_errors += 1
            skipped = read_errors + missing_uids + conversion_errors
            if skipped:
                _logger.info(
                    "Folder indexing skipped %d of %d file(s) "
                    "(read_errors=%d, missing_uids=%d, conversion_errors=%d)",
                    skipped,
                    len(paths),
                    read_errors,
                    missing_uids,
                    conversion_errors,
                )
            store = StudyIndexStore(self._db_path, self._passphrase)
            store.init_schema()
            store.upsert_rows(rows)
            self.finished_ok.emit(len(rows))
        except Exception as e:
            _logger.debug("%s", sanitized_format_exc())
            self.failed.emit(f"{type(e).__name__}: {e}")
