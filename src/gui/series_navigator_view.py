"""
Qt widgets for the series navigator bar: study divider/label and series thumbnails.

Used by gui.series_navigator.SeriesNavigator. Thumbnail context menus call into
the parent SeriesNavigator via a lazy import to avoid import cycles.

Inputs/outputs: standard Qt widget behavior.
Requirements: PySide6, PIL, numpy, gui.navigator_colors.
"""
import numpy as np
from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QImage,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QVBoxLayout,
)

from gui.navigator_colors import SUBWINDOW_DOT_COLORS, subwindow_slot_display_number
from gui.untrusted_text import literal_tooltip
from utils.privacy.console import print_redacted


class StudyDivider(QFrame):
    """
    Visual separator widget between studies in the series navigator.
    
    Displays a thin vertical line to separate series from different studies.
    Spans both the label row and thumbnail row.
    """

    def __init__(self, parent=None):
        """
        Initialize study divider.
        
        Args:
            parent: Parent widget
        """
        super().__init__(parent)
        # Set fixed width, height will span both rows (label + thumbnail)
        # Height: label row (18px) + thumbnail row (68px) + border (2px) + margins = 95px
        # Narrower divider: 2px instead of 3px, lighter color: #666666 instead of #888888
        self.setFixedSize(2, 95)
        self.setStyleSheet("QFrame { background-color: #666666; border: none; }")


class StudyLabel(QFrame):
    """
    Study label widget displaying study description or UID.
    
    Shows StudyDescription if available, otherwise displays truncated StudyInstanceUID.
    Thin row above thumbnails, left-aligned, spans full width of study's thumbnails.
    """

    def __init__(self, study_label_text: str, parent=None):
        """
        Initialize study label.
        
        Args:
            study_label_text: Text to display (study description or UID)
            parent: Parent widget
        """
        super().__init__(parent)
        # Set fixed height for thin row, width will be set dynamically
        self.setFixedHeight(18)
        self.setMinimumWidth(68)  # Minimum width of one thumbnail
        # No frame style - we don't want any borders
        self.setFrameStyle(QFrame.Shape.NoFrame)
        # Background color is set via global stylesheet in main_window.py for theme awareness
        # Dark theme: #2a2a2a, Light theme: #e0e0e0
        # No borders
        self.setStyleSheet(
            "QFrame { "
            "border: none; "
            "border-radius: 0px; "
            "}"
        )

        # Create label for text (PlainText: DICOM tags may look like HTML)
        self.label = QLabel(self)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setText(study_label_text)
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.label.setWordWrap(False)
        # Text color will adapt to theme via parent stylesheet
        self.label.setStyleSheet(
            "QLabel { "
            "background-color: transparent; "
            "font-weight: bold; "
            "font-size: 9pt; "
            "padding: 2px 5px; "
            "}"
        )

        # Layout for label
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)

    def set_text(self, text: str) -> None:
        """
        Update the label text.
        
        Args:
            text: New text to display
        """
        self.label.setText(text)

    def set_width(self, width: int) -> None:
        """
        Set the width of the label to span thumbnails.
        
        Args:
            width: Width in pixels
        """
        self.setFixedWidth(width)

    def apply_navigator_tooltip(self, text: str) -> None:
        """
        Set the hover tooltip on the frame and inner label.

        Qt may deliver hover to the child ``QLabel``; mirroring the string keeps
        the tooltip visible regardless of which child is hit-tested.
        """
        wrapped = literal_tooltip(text)
        self.setToolTip(wrapped)
        self.label.setToolTip(wrapped)


class SeriesThumbnail(QFrame):
    """
    Individual thumbnail widget for a series.
    
    Displays first slice image with series number overlaid.
    """

    clicked = Signal(str)  # Emitted with series_uid when clicked
    instance_clicked = Signal(str, str, int)  # Emitted with (study_uid, series_uid, target_slice_index)
    show_file_requested = Signal(str, str)  # Emitted with (study_uid, series_uid) when "Show file" is requested
    about_this_file_requested = Signal(str, str)  # Emitted with (study_uid, series_uid) when "About This File" is requested
    close_series_signal = Signal(str, str)  # Emitted with (study_uid, series_uid) when "Close This Series" is selected
    close_study_signal = Signal(str)  # Emitted with study_uid when "Close This Study" is selected

    def __init__(self, series_uid: str, series_number: int, thumbnail_image: Image.Image | None, study_uid: str = "", parent=None,
                 display_label: str | None = None, target_slice_index: int | None = None,
                 thumbnail_size: int = 68):
        """
        Initialize series thumbnail.
        
        Args:
            series_uid: Series instance UID
            series_number: Series number to display
            thumbnail_image: PIL Image for thumbnail (or None)
            study_uid: Study Instance UID (required for file path lookup)
            parent: Parent widget
        """
        super().__init__(parent)
        self.series_uid = series_uid
        self.series_number = series_number
        self.thumbnail_image = thumbnail_image
        self.study_uid = study_uid
        self.display_label = display_label
        self.target_slice_index = target_slice_index
        self.is_current = False
        self._instance_count = 1
        self._max_frame_count = 1
        # When True (default), always paint a compact slice/frame count badge on the thumbnail.
        self._show_slice_frame_count_badge: bool = True
        # Subwindow slot indices (0–3) whose series is displayed here — small colored digits in the corner
        self._dot_slots: list[int] = []
        self.drag_start_position = QPoint()
        self._drag_started = False

        # Set fixed size for thumbnails (85% of 80x80 to fit smaller navigator height)
        self.setFixedSize(thumbnail_size, thumbnail_size)
        self.setFrameStyle(QFrame.Shape.Box)
        self.setLineWidth(1)
        # Darker border: #444444 instead of #555555
        self.setStyleSheet("QFrame { border: 1px solid #444444; }")

        # Enable mouse tracking for hover effects
        self.setMouseTracking(True)

    def update_thumbnail_image(self, image: Image.Image | None) -> None:
        """Replace the thumbnail image and repaint.

        Called by deferred thumbnail generation after the initial placeholder
        layout has already been shown to the user.

        Args:
            image: New PIL Image to display, or None to keep the placeholder.
        """
        self.thumbnail_image = image
        self.update()

    def set_current(self, is_current: bool) -> None:
        """
        Set whether this is the current series.

        Args:
            is_current: True if this is the current series
        """
        self.is_current = is_current
        if is_current:
            self.setStyleSheet("QFrame { border: 2px solid #00aaff; background-color: rgba(0, 170, 255, 0.1); }")
        else:
            # Darker border: #444444 instead of #555555
            self.setStyleSheet("QFrame { border: 1px solid #444444; }")
        self.update()

    def set_subwindow_dots(self, slot_indices: list[int]) -> None:
        """
        Set which subwindow slot indices are currently displaying this series.
        Each occupied slot renders a very small colored window number (1–4) in
        the top-right corner.

        Args:
            slot_indices: List of subwindow slot indices (0–3) currently showing
                          this series. Pass an empty list to clear indicators.
        """
        self._dot_slots = list(slot_indices)
        self.update()  # Trigger repaint

    def set_multiframe_info(self, instance_count: int, max_frame_count: int) -> None:
        """Store per-series multiframe summary for painting the thumbnail badge."""
        self._instance_count = max(1, int(instance_count))
        self._max_frame_count = max(1, int(max_frame_count))
        self.update()

    def set_show_slice_frame_count_badge(self, show: bool) -> None:
        """Show or hide the bottom slice/frame count badge (navigator setting)."""
        self._show_slice_frame_count_badge = bool(show)
        self.update()

    def _get_multiframe_indicator_text(self) -> str:
        """
        Compact slice/frame summary for the bottom badge.

        When ``_show_slice_frame_count_badge`` is True (default): always show a
        short label — instance count as slices when single-frame, ``Nf`` for
        single-instance multi-frame, or ``Ni×Nf`` when both exceed 1.

        When False: preserve legacy behaviour (badge only for multi-frame).
        """
        ic = self._instance_count
        mf = self._max_frame_count
        if self._show_slice_frame_count_badge:
            if mf <= 1:
                return str(ic)
            if ic == 1:
                return f"{mf}f"
            return f"{ic}×{mf}"
        if mf <= 1:
            return ""
        if ic > 1:
            return f"{ic}i x {mf}f"
        return f"{mf}fr"

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Handle mouse press and start possible drag operation."""
        if event.button() == Qt.MouseButton.LeftButton:
            # Store press position for drag detection and reset drag flag
            self.drag_start_position = event.pos()
            self._drag_started = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Handle mouse move to start drag operation."""
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return

        if not hasattr(self, 'drag_start_position'):
            return

        # Check if mouse has moved enough to start drag
        if (event.pos() - self.drag_start_position).manhattanLength() < 10:
            return  # Not enough movement

        # We are starting a drag, so later mouseRelease should not count as a click.
        self._drag_started = True

        # Create drag object
        drag = QDrag(self)
        mime_data = QMimeData()
        # Per-instance thumbnail: include study + slice so drop opens that instance, not slice 0.
        if (
            self.target_slice_index is not None
            and self.study_uid
            and str(self.study_uid).strip()
        ):
            mime_data.setText(
                "dv3_assign\t"
                f"{self.study_uid}\t{self.series_uid}\t{int(self.target_slice_index)}"
            )
        elif self.target_slice_index is not None:
            mime_data.setText(
                f"series_uid:{self.series_uid}:{int(self.target_slice_index)}"
            )
        else:
            mime_data.setText(f"series_uid:{self.series_uid}")
        drag.setMimeData(mime_data)

        # Create drag pixmap (thumbnail of this series)
        if self.thumbnail_image is not None:
            # Create a small pixmap from thumbnail
            pixmap = QPixmap.fromImage(self._thumbnail_to_qimage(self.thumbnail_image))
            # Scale to reasonable drag size
            drag_pixmap = pixmap.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            drag.setPixmap(drag_pixmap)
            drag.setHotSpot(QPoint(32, 32))

        # Execute drag
        drag.exec(Qt.DropAction.CopyAction)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Emit clicked only if this was not part of a drag."""
        if event.button() == Qt.MouseButton.LeftButton:
            if not getattr(self, "_drag_started", False):
                if self.target_slice_index is not None and self.study_uid:
                    self.instance_clicked.emit(self.study_uid, self.series_uid, self.target_slice_index)
                else:
                    self.clicked.emit(self.series_uid)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        """
        Handle right-click context menu event.
        
        Args:
            event: Context menu event
        """
        from PySide6.QtWidgets import QMenu

        # Only show context menu if we have study_uid (required for file path lookup)
        if not self.study_uid:
            return

        context_menu = QMenu(self)
        navigator = self._get_series_navigator()

        # Close actions (top of menu — primary new feature)
        close_series_action = context_menu.addAction("Close This Series")
        close_series_action.triggered.connect(
            lambda: self.close_series_signal.emit(self.study_uid, self.series_uid)
        )

        close_study_action = context_menu.addAction("Close This Study")
        close_study_action.triggered.connect(
            lambda: self.close_study_signal.emit(self.study_uid)
        )

        if navigator is not None:
            context_menu.addSeparator()
            add_show = getattr(navigator, "_add_show_instances_action", None)
            if callable(add_show):
                add_show(context_menu, self.study_uid, self.series_uid)

        context_menu.addSeparator()

        # Add "DICOM File Info" action
        about_this_file_action = context_menu.addAction("DICOM File Info...")
        about_this_file_action.triggered.connect(
            lambda: self.about_this_file_requested.emit(self.study_uid, self.series_uid)
        )

        # Add "Show File in File Explorer" action
        show_file_action = context_menu.addAction("Show File in File Explorer")
        show_file_action.triggered.connect(
            lambda: self.show_file_requested.emit(self.study_uid, self.series_uid)
        )

        # Show context menu at cursor position
        context_menu.exec(event.globalPos())

    def _get_series_navigator(self):
        """Walk up the parent chain to find the owning series navigator."""
        # Avoid importing ``gui.series_navigator`` at module level (Pyright import cycle).
        parent = self.parentWidget()
        while parent is not None:
            if parent.__class__.__name__ == "SeriesNavigator":
                return parent
            parent = parent.parentWidget()
        return None

    def _thumbnail_to_qimage(self, pil_image) -> QImage:
        """Convert PIL Image to QImage for drag pixmap."""
        try:
            img_array = np.array(pil_image)
            if not img_array.flags['C_CONTIGUOUS']:
                img_array = np.ascontiguousarray(img_array)

            if pil_image.mode == 'L':
                height, width = img_array.shape
                return QImage(img_array.data, width, height, width, QImage.Format.Format_Grayscale8)
            elif pil_image.mode == 'RGB':
                height, width, _channels = img_array.shape
                return QImage(img_array.data, width, height, width * 3, QImage.Format.Format_RGB888)
            else:
                rgb_image = pil_image.convert('RGB')
                img_array = np.array(rgb_image)
                if not img_array.flags['C_CONTIGUOUS']:
                    img_array = np.ascontiguousarray(img_array)
                height, width, _channels = img_array.shape
                return QImage(img_array.data, width, height, width * 3, QImage.Format.Format_RGB888)
        except Exception:
            # Fallback: create empty QImage
            return QImage(64, 64, QImage.Format.Format_RGB888)

    def paintEvent(self, event) -> None:
        """Paint thumbnail image with series number overlay."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw thumbnail image if available
        if self.thumbnail_image is not None:
            try:
                # Validate image dimensions
                if self.thumbnail_image.width <= 0 or self.thumbnail_image.height <= 0:
                    raise ValueError("Invalid image dimensions")

                # Convert PIL Image to QPixmap via numpy array (more reliable than tobytes)
                # Convert PIL Image to numpy array first
                img_array = np.array(self.thumbnail_image)

                # Ensure array is contiguous and in correct format
                if not img_array.flags['C_CONTIGUOUS']:
                    img_array = np.ascontiguousarray(img_array)

                # Convert to QImage based on image mode
                if self.thumbnail_image.mode == 'L':
                    # Grayscale: shape is (height, width)
                    height, width = img_array.shape
                    qimage = QImage(img_array.data, width, height,
                                  width, QImage.Format.Format_Grayscale8)
                elif self.thumbnail_image.mode == 'RGB':
                    # RGB: shape is (height, width, 3)
                    height, width, _channels = img_array.shape
                    qimage = QImage(img_array.data, width, height,
                                  width * 3, QImage.Format.Format_RGB888)
                else:
                    # Convert to RGB first
                    rgb_image = self.thumbnail_image.convert('RGB')
                    img_array = np.array(rgb_image)
                    if not img_array.flags['C_CONTIGUOUS']:
                        img_array = np.ascontiguousarray(img_array)
                    height, width, _channels = img_array.shape
                    qimage = QImage(img_array.data, width, height,
                                  width * 3, QImage.Format.Format_RGB888)

                # Validate QImage was created successfully
                if qimage.isNull():
                    raise ValueError("Failed to create QImage")

                pixmap = QPixmap.fromImage(qimage)
                if pixmap.isNull():
                    raise ValueError("Failed to create QPixmap")

                # Scale to fit thumbnail size (maintain aspect ratio)
                scaled_pixmap = pixmap.scaled(self.width() - 4, self.height() - 4,
                                             Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)
                # Center the image
                x = (self.width() - scaled_pixmap.width()) // 2
                y = (self.height() - scaled_pixmap.height()) // 2
                painter.drawPixmap(x, y, scaled_pixmap)
            except Exception as e:
                # Draw placeholder if image conversion fails
                print_redacted(f"Error painting thumbnail: {e}")
                painter.fillRect(self.rect(), QColor(128, 128, 128))
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Error")
        else:
            # Draw placeholder if no image
            # Check if this might be a compression error by checking if thumbnail is compression error marker
            if (self.thumbnail_image is not None and
                hasattr(self.thumbnail_image, 'size') and
                self.thumbnail_image.size == (57, 57)):
                # Might be compression error thumbnail - use different color
                painter.fillRect(self.rect(), QColor(200, 150, 150))  # Light red
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "COMP")
            else:
                painter.fillRect(self.rect(), QColor(128, 128, 128))
                painter.setPen(QColor(255, 255, 255))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No Image")

        # Draw series number overlay (top-left corner)
        painter.setPen(QColor(255, 255, 0))  # Yellow text
        painter.setBrush(QColor(0, 0, 0, 180))  # Semi-transparent black background
        font = QFont()
        font.setBold(True)
        font.setPointSize(9)
        painter.setFont(font)

        series_text = self.display_label if self.display_label else f"S{self.series_number}"
        text_rect = painter.fontMetrics().boundingRect(series_text)
        padding = 4
        bg_rect = text_rect.adjusted(-padding, -padding, padding, padding)
        # Position in top-left corner with padding
        top_left = self.rect().topLeft()
        bg_rect.moveTopLeft(QPoint(int(top_left.x()) + padding, int(top_left.y()) + padding))

        # Draw background rectangle
        painter.drawRect(bg_rect)
        # Draw text
        painter.drawText(bg_rect, Qt.AlignmentFlag.AlignCenter, series_text)

        indicator_text = self._get_multiframe_indicator_text()
        if indicator_text:
            indicator_font = QFont()
            indicator_font.setBold(True)
            indicator_font.setPointSize(7)
            painter.setFont(indicator_font)
            fm = painter.fontMetrics()
            text_w = fm.horizontalAdvance(indicator_text)
            text_h = fm.height()
            padding = 3
            bottom_left = self.rect().bottomLeft()
            x = int(bottom_left.x()) + padding
            y_bottom = int(bottom_left.y()) - padding
            text_rect = QRect(x, y_bottom - text_h, text_w, text_h)
            # Text only: full-opacity yellow (same size/placement as before; no badge box).
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QColor(255, 255, 0))
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                indicator_text,
            )

        # Colored window numbers (1–4) in the top-right; rightmost = first slot in list.
        if self._dot_slots:
            DOT_MARGIN = 3
            GAP = 1
            slot_font = QFont()
            slot_font.setBold(True)
            slot_font.setPointSize(9)
            painter.setFont(slot_font)
            fm = painter.fontMetrics()
            pieces: list[tuple[int, str]] = []
            total_w = 0
            for slot_idx in self._dot_slots:
                ch = subwindow_slot_display_number(slot_idx)
                w = fm.horizontalAdvance(ch)
                pieces.append((slot_idx, ch))
                total_w += w
            total_w += GAP * max(0, len(pieces) - 1)
            x = self.width() - DOT_MARGIN - total_w
            y_top = DOT_MARGIN
            for i, (slot_idx, ch) in enumerate(pieces):
                w = fm.horizontalAdvance(ch)
                h = fm.height()
                rect = QRect(int(x), int(y_top), w, h)
                fill = QColor(SUBWINDOW_DOT_COLORS.get(slot_idx, "#FFFFFF"))
                for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    painter.setPen(QPen(QColor(0, 0, 0, 210)))
                    painter.drawText(rect.translated(ox, oy), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, ch)
                painter.setPen(QPen(fill))
                painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, ch)
                x += w + (GAP if i < len(pieces) - 1 else 0)

