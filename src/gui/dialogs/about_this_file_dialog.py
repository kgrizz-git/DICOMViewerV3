"""
About This File Dialog

This module provides a dialog that displays detailed information about the current DICOM file.

Inputs:
    - DICOM dataset
    - File path
    
Outputs:
    - Displayed file information with explanations
    
Requirements:
    - PySide6 for dialog components
    - pydicom for DICOM data access
"""

from collections.abc import Callable, Iterable
from pathlib import Path

from pydicom.dataset import Dataset
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.series_file_list import (
    SeriesFileEntry,
    SeriesFileSource,
    SeriesGeneration,
    normalize_series_file_path,
)
from gui.untrusted_text import literal_tooltip

_ACTIVE_FILE_MARKER = "●"
_EMPTY_VALUE = "—"


class AboutThisFileDialog(QDialog):
    """
    Dialog that displays detailed information about the current DICOM file.
    
    Features:
    - Non-modal (can stay open)
    - Updates automatically when slice or subwindow changes
    - Shows file, study, series, and image information
    - Includes explanations for technical terms
    """

    def __init__(self, parent=None):
        """
        Initialize the About This File dialog.
        
        Args:
            parent: Parent widget
        """
        super().__init__(parent)

        self.setWindowTitle("DICOM File Info")
        self.setModal(False)  # Non-modal so it can stay open
        self.resize(600, 700)

        self.dataset: Dataset | None = None
        self.file_path: str | None = None
        self._series_id: tuple[str, str, int] | None = None
        self._series_generation: SeriesGeneration | None = None
        self._series_generation_provider: (
            Callable[[], SeriesGeneration | None] | None
        ) = None
        self._series_provider: Callable[[], list[SeriesFileEntry]] | None = None
        self._series_dataset_count: Callable[[], int] | None = None
        self._file_entries: list[SeriesFileEntry] | None = None
        self._file_rows: dict[str, QTreeWidgetItem] = {}
        self._active_item: QTreeWidgetItem | None = None
        self._mark_active_file = True

        self.files_toggle = QToolButton()
        self.copy_files_button = QPushButton("Copy list")
        self.files_header_widget = QWidget()
        self.files_tree = QTreeWidget()

        self._create_ui()

    def _create_ui(self) -> None:
        """Create the UI components."""
        layout = QVBoxLayout(self)

        # Create scroll area for content
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # Create content widget
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setSpacing(15)
        content_layout.setContentsMargins(10, 10, 10, 10)

        # Store labels for updating
        self.labels = {}

        # File Information Group
        file_group = QGroupBox("File Information")
        file_layout = QVBoxLayout()
        file_layout.setSpacing(8)

        self._add_info_field(file_layout, "Folder Path", "folder_path",
                            "The directory containing this DICOM file")
        self._add_info_field(file_layout, "Filename", "filename",
                            "The name of the DICOM file")

        file_group.setLayout(file_layout)
        content_layout.addWidget(file_group)

        # Study Information Group
        study_group = QGroupBox("Study Information")
        study_layout = QVBoxLayout()
        study_layout.setSpacing(8)

        self._add_info_field(study_layout, "Study Description", "study_description",
                            "A description of the imaging study")
        self._add_info_field(study_layout, "Study Instance UID", "study_instance_uid",
                            "Unique identifier for this study")

        study_group.setLayout(study_layout)
        content_layout.addWidget(study_group)

        # Series Information Group
        series_group = QGroupBox("Series Information")
        series_layout = QVBoxLayout()
        series_layout.setSpacing(8)

        self._add_info_field(series_layout, "Series Description", "series_description",
                            "A description of this image series")
        self._add_info_field(series_layout, "Series Number", "series_number",
                            "The number assigned to this series")
        self._add_info_field(series_layout, "Series Instance UID", "series_instance_uid",
                            "Unique identifier for this series")

        series_group.setLayout(series_layout)
        content_layout.addWidget(series_group)

        # Image Information Group
        image_group = QGroupBox("Image Information")
        image_layout = QVBoxLayout()
        image_layout.setSpacing(8)

        self._add_info_field(image_layout, "Modality", "modality",
                            "The type of imaging modality (e.g., CT, MR, US)")
        self._add_info_field(image_layout, "Transfer Syntax", "transfer_syntax",
                            "The encoding format used for the DICOM data")
        self._add_info_field(image_layout, "Photometric Interpretation", "photometric_interpretation",
                            "How pixel values represent color/grayscale (e.g., MONOCHROME2, RGB)")
        self._add_info_field(image_layout, "Samples per Pixel", "samples_per_pixel",
                            "Number of color components per pixel (1 = grayscale, 3 = color)")
        self._add_info_field(image_layout, "Number of Rows", "rows",
                            "Height of the image in pixels")
        self._add_info_field(image_layout, "Number of Columns", "columns",
                            "Width of the image in pixels")
        self._add_info_field(image_layout, "Number of Frames", "number_of_frames",
                            "Number of frames in a multi-frame image (1 if single frame)")

        image_group.setLayout(image_layout)
        content_layout.addWidget(image_group)

        # Add stretch at end
        content_layout.addStretch()

        scroll_area.setWidget(content_widget)
        layout.addWidget(scroll_area, 1)

        self._create_files_section(layout)

    def _create_files_section(self, layout: QVBoxLayout) -> None:
        """Build the collapsible "Files in this Series" section (hidden until used)."""
        header_layout = QHBoxLayout()
        self.files_toggle.setCheckable(True)
        self.files_toggle.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.files_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.files_toggle.setText("Files in this Series")
        self.copy_files_button.setEnabled(False)
        self.copy_files_button.clicked.connect(self._copy_file_list)
        header_layout.addWidget(self.files_toggle)
        header_layout.addStretch()
        header_layout.addWidget(self.copy_files_button)

        self.files_header_widget.setLayout(header_layout)
        self.files_header_widget.setVisible(False)
        layout.addWidget(self.files_header_widget)

        self.files_tree.setColumnCount(5)
        self.files_tree.setHeaderLabels(["", "Slice", "File", "Instance", "Frames"])
        self.files_tree.setRootIsDecorated(False)
        self.files_tree.setSortingEnabled(False)
        self.files_tree.setMinimumHeight(160)
        self.files_tree.setMaximumHeight(260)
        self.files_tree.setVisible(False)
        header = self.files_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.files_tree)

        self.files_toggle.toggled.connect(self._on_files_toggled)

    def _add_info_field(self, layout: QVBoxLayout, label_text: str, key: str, explanation: str) -> None:
        """
        Add an information field with label, value, and explanation.
        
        Args:
            layout: Layout to add to
            label_text: Label text
            key: Key for storing the value label
            explanation: Explanation text
        """
        # Label
        label = QLabel(f"<b>{label_text}:</b>")
        label.setWordWrap(True)
        layout.addWidget(label)

        # Value
        value_label = QLabel("—")
        value_label.setTextFormat(Qt.TextFormat.PlainText)
        value_label.setWordWrap(True)
        value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(value_label)
        self.labels[key] = value_label

        # Explanation
        explanation_label = QLabel(f"<i>{explanation}</i>")
        explanation_label.setWordWrap(True)
        explanation_label.setStyleSheet("color: gray; font-size: 10pt;")
        layout.addWidget(explanation_label)

    def update_file_info(
        self,
        dataset: Dataset | None,
        file_path: str | None = None,
        *,
        series_file_source: SeriesFileSource | None = None,
        mark_active_file: bool = True,
    ) -> None:
        """
        Update the displayed file information.

        Args:
            dataset: DICOM dataset (can be None)
            file_path: Path to the DICOM file (can be None)
            series_file_source: Lazy source for the series' file list (None hides it)
            mark_active_file: False for derived views (MPR) where no file contains
                the displayed image; the list is still shown without a marker
        """
        self.dataset = dataset
        self.file_path = file_path
        self._mark_active_file = mark_active_file
        self._apply_series_source(series_file_source)

        # Update file information
        if file_path:
            path_obj = Path(file_path)
            self.labels["folder_path"].setText(str(path_obj.parent))
            self.labels["filename"].setText(path_obj.name)
        else:
            self.labels["folder_path"].setText("—")
            self.labels["filename"].setText("—")

        # Update DICOM information
        if dataset is None:
            # Clear all fields
            for key in ["study_description", "study_instance_uid", "series_description",
                       "series_number", "series_instance_uid", "modality", "transfer_syntax",
                       "photometric_interpretation", "samples_per_pixel", "rows", "columns",
                       "number_of_frames"]:
                self.labels[key].setText("—")
            return

        # Extract DICOM tags
        # Study information
        study_desc = getattr(dataset, 'StudyDescription', None)
        self.labels["study_description"].setText(str(study_desc) if study_desc else "—")

        study_uid = getattr(dataset, 'StudyInstanceUID', None)
        self.labels["study_instance_uid"].setText(str(study_uid) if study_uid else "—")

        # Series information
        series_desc = getattr(dataset, 'SeriesDescription', None)
        self.labels["series_description"].setText(str(series_desc) if series_desc else "—")

        series_number = getattr(dataset, 'SeriesNumber', None)
        self.labels["series_number"].setText(str(series_number) if series_number is not None else "—")

        series_uid = getattr(dataset, 'SeriesInstanceUID', None)
        self.labels["series_instance_uid"].setText(str(series_uid) if series_uid else "—")

        # Image information
        modality = getattr(dataset, 'Modality', None)
        self.labels["modality"].setText(str(modality) if modality else "—")

        # Transfer Syntax
        transfer_syntax = None
        if hasattr(dataset, 'file_meta') and hasattr(dataset.file_meta, 'TransferSyntaxUID'):
            transfer_syntax = str(dataset.file_meta.TransferSyntaxUID)
            # Add human-readable name if known
            transfer_syntax_names = {
                '1.2.840.10008.1.2': 'Implicit VR Little Endian',
                '1.2.840.10008.1.2.1': 'Explicit VR Little Endian',
                '1.2.840.10008.1.2.2': 'Explicit VR Big Endian',
                '1.2.840.10008.1.2.4.50': 'JPEG Baseline (Process 1)',
                '1.2.840.10008.1.2.4.51': 'JPEG Extended (Process 2 & 4)',
                '1.2.840.10008.1.2.4.57': 'JPEG Lossless, Non-Hierarchical (Process 14)',
                '1.2.840.10008.1.2.4.70': 'JPEG Lossless, Non-Hierarchical (Process 14 [Selection Value 1])',
                '1.2.840.10008.1.2.4.80': 'JPEG-LS Lossless',
                '1.2.840.10008.1.2.4.81': 'JPEG-LS Lossy (Near-Lossless)',
                '1.2.840.10008.1.2.4.90': 'JPEG 2000 Image Compression (Lossless Only)',
                '1.2.840.10008.1.2.4.91': 'JPEG 2000 Image Compression',
            }
            if transfer_syntax in transfer_syntax_names:
                transfer_syntax = f"{transfer_syntax_names[transfer_syntax]} ({transfer_syntax})"
        self.labels["transfer_syntax"].setText(transfer_syntax if transfer_syntax else "—")

        # Photometric Interpretation
        photometric = getattr(dataset, 'PhotometricInterpretation', None)
        self.labels["photometric_interpretation"].setText(str(photometric) if photometric else "—")

        # Samples per Pixel
        samples = getattr(dataset, 'SamplesPerPixel', None)
        self.labels["samples_per_pixel"].setText(str(samples) if samples is not None else "—")

        # Rows and Columns
        rows = getattr(dataset, 'Rows', None)
        self.labels["rows"].setText(str(rows) if rows is not None else "—")

        columns = getattr(dataset, 'Columns', None)
        self.labels["columns"].setText(str(columns) if columns is not None else "—")

        # Number of Frames
        num_frames = getattr(dataset, 'NumberOfFrames', None)
        if num_frames is None:
            # If NumberOfFrames is not present, assume single frame
            num_frames = 1
        self.labels["number_of_frames"].setText(str(num_frames))

    # -- series file list ---------------------------------------------------

    def _apply_series_source(self, source: SeriesFileSource | None) -> None:
        """Adopt the newest source; rebuild the list only when the series changes."""
        self._series_provider = source.entries if source is not None else None
        self._series_dataset_count = source.dataset_count if source is not None else None
        self._series_generation_provider = (
            source.generation if source is not None else None
        )
        new_id = source.series_id if source is not None else None
        new_generation = source.generation() if source is not None else None
        same_generation = (
            self._series_generation is None
            if new_generation is None
            else new_generation.matches(self._series_generation)
        )
        if new_id == self._series_id and same_generation:
            self._update_active_file()
            return
        self._series_id = new_id
        self._series_generation = new_generation
        self._file_entries = None
        self._file_rows = {}
        self._active_item = None
        self.files_tree.clear()
        self.copy_files_button.setEnabled(False)
        if new_id is None:
            self.files_toggle.setChecked(False)
            self.files_tree.setVisible(False)
            self.files_header_widget.setVisible(False)
            self.files_toggle.setText("Files in this Series")
            return
        self.files_header_widget.setVisible(True)
        self.files_toggle.setText(f"Files in this Series ({new_id[2]} images)")
        if self.files_toggle.isChecked():
            self._populate_files()
        else:
            self.files_tree.setVisible(False)

    def _on_files_toggled(self, checked: bool) -> None:
        """Show or hide the file list; build it on first expand."""
        self.files_tree.setVisible(checked)
        self.files_toggle.setArrowType(
            Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow
        )
        if checked:
            self._populate_files()

    def _populate_files(self) -> None:
        """Build the tree once per series change, then just re-mark the active row."""
        if self._series_id is None:
            return
        if self._file_entries is None:
            self._build_file_list()
            return
        self._update_active_file()

    def _build_file_list(self) -> None:
        """Call the provider once and populate rows, header, copy, and marker."""
        provider = self._series_provider
        entries = list(provider()) if provider is not None else []
        self._file_entries = entries
        self._file_rows = {}
        self._populate_file_rows(entries)
        self.copy_files_button.setEnabled(any(entry.path for entry in entries))
        self._update_files_header(entries)
        self._update_active_file()
        if self._active_item is not None:
            self.files_tree.scrollToItem(self._active_item)

    def _populate_file_rows(self, entries: list[SeriesFileEntry]) -> None:
        """Add one tree row per entry, batching repaints."""
        self._active_item = None
        self.files_tree.setUpdatesEnabled(False)
        try:
            self.files_tree.clear()
            for entry in entries:
                item = self._build_file_row(entry)
                self.files_tree.addTopLevelItem(item)
                if entry.key is not None:
                    self._file_rows[entry.key] = item
        finally:
            self.files_tree.setUpdatesEnabled(True)

    @classmethod
    def _build_file_row(cls, entry: SeriesFileEntry) -> QTreeWidgetItem:
        """One row: marker, slice range, file name, instance number, frames."""
        instance = _EMPTY_VALUE if entry.instance_number is None else str(entry.instance_number)
        frames = _EMPTY_VALUE if entry.frame_first is None else str(entry.slice_count)
        item = QTreeWidgetItem(
            ["", cls._slice_text(entry), entry.display_name, instance, frames]
        )
        if entry.path:
            item.setToolTip(2, literal_tooltip(entry.path))
        return item

    @staticmethod
    def _slice_text(entry: SeriesFileEntry) -> str:
        """1-based slice position/range for one file."""
        first = entry.slice_first + 1
        if entry.slice_count == 1:
            return str(first)
        last = entry.slice_last + 1
        if entry.slice_count == entry.slice_last - entry.slice_first + 1:
            return f"{first}–{last}"
        return f"{first}–{last} ({entry.slice_count})"

    def _update_files_header(self, entries: list[SeriesFileEntry]) -> None:
        """Header counts from the built entries (rows and slices cannot drift)."""
        if self._series_id is None:
            return
        files = sum(1 for entry in entries if entry.path is not None)
        images = sum(entry.slice_count for entry in entries)
        file_word = "file" if files == 1 else "files"
        if files == images:
            text = f"Files in this Series ({files} {file_word})"
        else:
            text = f"Files in this Series ({files} {file_word}, {images} images)"
        self.files_toggle.setText(text)

    def _update_active_file(self) -> None:
        """Move the marker to the row whose file contains the displayed slice."""
        previous = self._active_item
        self._active_item = None
        if previous is not None:
            previous.setText(0, "")
        if not self._mark_active_file or not self.file_path or not self._file_rows:
            return
        item = self._file_rows.get(normalize_series_file_path(self.file_path))
        if item is not None:
            item.setText(0, _ACTIVE_FILE_MARKER)
            self._active_item = item

    def clear_active_file_marker(self) -> None:
        """Stop marking a file: the displayed image is derived (MPR), not a file."""
        self._mark_active_file = False
        self._update_active_file()

    def invalidate_file_list(self, appended_series: Iterable[tuple[str, str]]) -> None:
        """Refresh only an affected series, without building a collapsed list."""
        if self._series_id is None or self._series_provider is None:
            return
        study_uid, series_uid, current_count = self._series_id
        if (study_uid, series_uid) not in set(appended_series):
            return
        count_fn = self._series_dataset_count
        count = count_fn() if count_fn is not None else current_count
        ref_fn = self._series_generation_provider
        self._series_generation = (
            ref_fn() if ref_fn is not None else self._series_generation
        )
        self._series_id = (study_uid, series_uid, count)
        self._file_entries = None
        self._file_rows = {}
        self._active_item = None
        self.files_tree.clear()
        self.copy_files_button.setEnabled(False)
        if self.files_toggle.isChecked():
            self._build_file_list()
        else:
            self.files_toggle.setText(f"Files in this Series ({count} images)")

    def _copy_file_list(self) -> None:
        """Copy the displayed files' full paths, one per line."""
        paths = [entry.path for entry in (self._file_entries or []) if entry.path]
        if not paths:
            return
        QApplication.clipboard().setText("\n".join(paths))

