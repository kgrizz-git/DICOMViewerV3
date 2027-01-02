"""
Annotation paste handler for Radish DICOM Viewer.

Purpose: handle copy/cut/paste of ROI, measurement, crosshair, text, and arrow
annotations. Inputs are getters for current subwindow, managers, and scene
(via an app reference). Outputs are copy/cut/paste behavior.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QPointF, Qt

from gui.sub_window_container import SubWindowContainer

if TYPE_CHECKING:
    from tools.arrow_annotation_tool import ArrowAnnotationItem
    from tools.crosshair_manager import CrosshairItem
    from tools.measurement_tool import MeasurementItem
    from tools.roi_manager import ROIItem
    from tools.text_annotation_tool import TextAnnotationItem


class AnnotationPasteHandler:
    """Handles copy/cut/paste of annotations (ROIs, measurements, crosshairs, text, arrows)."""

    def __init__(self, app):
        self._app = app

    def get_selected_rois(self, subwindow: SubWindowContainer) -> list[ROIItem]:
        """
        Get selected ROI items from the scene.

        Args:
            subwindow: SubWindowContainer to get ROIs from

        Returns:
            List of selected ROIItem objects
        """
        selected_rois = []
        if subwindow and subwindow.image_viewer and subwindow.image_viewer.scene:
            try:
                selected_items = subwindow.image_viewer.scene.selectedItems()

                subwindows = self._app.multi_window_layout.get_all_subwindows()
                if subwindow in subwindows:
                    idx = subwindows.index(subwindow)
                    if idx in self._app.subwindow_managers:
                        roi_manager = self._app.subwindow_managers[idx]['roi_manager']
                        for item in selected_items:
                            key = (roi_manager.current_study_uid,
                                   roi_manager.current_series_uid,
                                   roi_manager.current_instance_identifier)
                            if key in roi_manager.rois:
                                for roi in roi_manager.rois[key]:
                                    if roi.item == item:
                                        selected_rois.append(roi)
                                        break
            except RuntimeError:
                pass
        return selected_rois

    def get_selected_measurements(self, subwindow: SubWindowContainer) -> list[MeasurementItem]:
        """
        Get selected measurement items from the scene.

        Args:
            subwindow: SubWindowContainer to get measurements from

        Returns:
            List of selected MeasurementItem objects
        """
        selected_measurements = []
        if subwindow and subwindow.image_viewer and subwindow.image_viewer.scene:
            try:
                selected_items = subwindow.image_viewer.scene.selectedItems()
                from tools.angle_measurement_items import (
                    AngleMeasurementItem,
                    DraggableAngleMeasurementText,
                )
                from tools.measurement_items import DraggableMeasurementText
                from tools.measurement_tool import MeasurementItem

                for item in selected_items:
                    if isinstance(item, (MeasurementItem, AngleMeasurementItem)):
                        selected_measurements.append(item)
                    elif (isinstance(item, DraggableMeasurementText) and item.measurement is not None) or (isinstance(item, DraggableAngleMeasurementText) and item.measurement is not None):
                        if item.measurement not in selected_measurements:
                            selected_measurements.append(item.measurement)
            except RuntimeError:
                pass
        return selected_measurements

    def get_selected_crosshairs(self, subwindow: SubWindowContainer) -> list[CrosshairItem]:
        """
        Get selected crosshair items from the scene.

        Args:
            subwindow: SubWindowContainer to get crosshairs from

        Returns:
            List of selected CrosshairItem objects
        """
        selected_crosshairs = []
        if subwindow and subwindow.image_viewer and subwindow.image_viewer.scene:
            try:
                selected_items = subwindow.image_viewer.scene.selectedItems()
                from tools.crosshair_manager import CrosshairItem

                for item in selected_items:
                    if isinstance(item, CrosshairItem):
                        selected_crosshairs.append(item)
            except RuntimeError:
                pass
        return selected_crosshairs

    def get_selected_text_annotations(self, subwindow: SubWindowContainer) -> list[TextAnnotationItem]:
        """
        Get selected text annotation items from the scene.

        Args:
            subwindow: SubWindowContainer to get text annotations from

        Returns:
            List of selected TextAnnotationItem objects
        """
        selected_text_annotations = []
        if subwindow and subwindow.image_viewer and subwindow.image_viewer.scene:
            try:
                selected_items = subwindow.image_viewer.scene.selectedItems()
                from tools.text_annotation_tool import TextAnnotationItem

                for item in selected_items:
                    if isinstance(item, TextAnnotationItem):
                        selected_text_annotations.append(item)
            except RuntimeError:
                pass
        return selected_text_annotations

    def get_selected_arrow_annotations(self, subwindow: SubWindowContainer) -> list[ArrowAnnotationItem]:
        """
        Get selected arrow annotation items from the scene.

        Args:
            subwindow: SubWindowContainer to get arrow annotations from

        Returns:
            List of selected ArrowAnnotationItem objects
        """
        selected_arrow_annotations = []
        if subwindow and subwindow.image_viewer and subwindow.image_viewer.scene:
            try:
                selected_items = subwindow.image_viewer.scene.selectedItems()
                from tools.arrow_annotation_tool import ArrowAnnotationItem

                for item in selected_items:
                    if isinstance(item, ArrowAnnotationItem):
                        selected_arrow_annotations.append(item)
            except RuntimeError:
                pass
        return selected_arrow_annotations

    def copy_annotations(self) -> None:
        """
        Copy selected annotations (ROIs, measurements, crosshairs, text, arrows) to clipboard.
        Only copies selected annotations. If nothing is selected, shows a status message.
        """
        subwindow = self._app._get_focused_subwindow()
        if not subwindow:
            return

        selected_rois = self.get_selected_rois(subwindow)
        selected_measurements = self.get_selected_measurements(subwindow)
        selected_crosshairs = self.get_selected_crosshairs(subwindow)
        selected_text_annotations = self.get_selected_text_annotations(subwindow)
        selected_arrow_annotations = self.get_selected_arrow_annotations(subwindow)

        total_count = (len(selected_rois) + len(selected_measurements) + len(selected_crosshairs) +
                      len(selected_text_annotations) + len(selected_arrow_annotations))
        if total_count == 0:
            self._app.main_window.update_status("No annotations selected")
            return

        subwindows = self._app.multi_window_layout.get_all_subwindows()
        if subwindow in subwindows:
            idx = subwindows.index(subwindow)
            if idx in self._app.subwindow_managers:
                roi_manager = self._app.subwindow_managers[idx]['roi_manager']
                self._app.annotation_clipboard.copy_annotations(
                    selected_rois,
                    selected_measurements,
                    selected_crosshairs,
                    roi_manager.current_study_uid,
                    roi_manager.current_series_uid,
                    roi_manager.current_instance_identifier,
                    text_annotations=selected_text_annotations,
                    arrow_annotations=selected_arrow_annotations,
                    operation="copy",
                )
                self._app.main_window.update_status(f"Copied {total_count} annotation(s)")

    def cut_annotations(self) -> None:
        """
        Cut selected annotations: copy to the annotation clipboard, then remove from the scene.

        Uses the same selection rules and focused-subwindow guards as ``copy_annotations``.
        Deletions go through per-subwindow coordinators so undo matches the Delete key.
        """
        subwindow = self._app._get_focused_subwindow()
        if not subwindow:
            return

        selected_rois = self.get_selected_rois(subwindow)
        selected_measurements = self.get_selected_measurements(subwindow)
        selected_crosshairs = self.get_selected_crosshairs(subwindow)
        selected_text_annotations = self.get_selected_text_annotations(subwindow)
        selected_arrow_annotations = self.get_selected_arrow_annotations(subwindow)

        total_count = (
            len(selected_rois)
            + len(selected_measurements)
            + len(selected_crosshairs)
            + len(selected_text_annotations)
            + len(selected_arrow_annotations)
        )
        if total_count == 0:
            self._app.main_window.update_status("No annotations selected")
            return

        subwindows = self._app.multi_window_layout.get_all_subwindows()
        if subwindow not in subwindows:
            return
        idx = subwindows.index(subwindow)
        if idx not in self._app.subwindow_managers:
            return

        managers = self._app.subwindow_managers[idx]
        roi_manager = managers["roi_manager"]
        self._app.annotation_clipboard.copy_annotations(
            selected_rois,
            selected_measurements,
            selected_crosshairs,
            roi_manager.current_study_uid,
            roi_manager.current_series_uid,
            roi_manager.current_instance_identifier,
            text_annotations=selected_text_annotations,
            arrow_annotations=selected_arrow_annotations,
            operation="cut",
        )

        self._delete_selected_annotations(
            managers,
            selected_rois,
            selected_measurements,
            selected_crosshairs,
            selected_text_annotations,
            selected_arrow_annotations,
        )

        self._app.main_window.update_status(f"Cut {total_count} annotation(s)")

    def _delete_selected_annotations(
        self,
        managers: dict[str, Any],
        selected_rois: list[Any],
        selected_measurements: list[Any],
        selected_crosshairs: list[Any],
        selected_text_annotations: list[Any],
        selected_arrow_annotations: list[Any],
    ) -> None:
        """Remove selected annotations via per-subwindow coordinators (undo-aware)."""
        roi_coordinator = managers.get("roi_coordinator")
        measurement_coordinator = managers.get("measurement_coordinator")
        crosshair_coordinator = managers.get("crosshair_coordinator")
        text_coordinator = managers.get("text_annotation_coordinator")
        arrow_coordinator = managers.get("arrow_annotation_coordinator")

        for roi in selected_rois:
            if roi_coordinator is not None and roi.item is not None:
                roi_coordinator.handle_roi_delete_requested(roi.item)

        for measurement in selected_measurements:
            if measurement_coordinator is not None:
                measurement_coordinator.handle_measurement_delete_requested(measurement)

        for crosshair in selected_crosshairs:
            if crosshair_coordinator is not None:
                crosshair_coordinator.handle_crosshair_delete_requested(crosshair)

        for text_ann in selected_text_annotations:
            if text_coordinator is not None:
                text_coordinator.handle_text_annotation_delete_requested(text_ann)

        for arrow in selected_arrow_annotations:
            if arrow_coordinator is not None:
                arrow_coordinator.handle_arrow_annotation_delete_requested(arrow)

    def paste_annotations(self) -> None:
        """
        Paste annotations from clipboard to current slice.

        Offset policy (see ``AnnotationClipboard.get_paste_offset``):
        same-slice copy nudges 10px; same-slice cut restores original coordinates;
        different slice uses no offset.
        """
        if not self._app.annotation_clipboard.has_data():
            return

        data = self._app.annotation_clipboard.paste_annotations()
        if not data or data.get('type') != 'dicom_viewer_annotations':
            return

        subwindow = self._app._get_focused_subwindow()
        if not subwindow:
            return

        subwindows = self._app.multi_window_layout.get_all_subwindows()
        if subwindow not in subwindows:
            return

        idx = subwindows.index(subwindow)
        if idx not in self._app.subwindow_managers:
            return

        managers = self._app.subwindow_managers[idx]
        roi_manager = managers['roi_manager']
        text_annotation_tool = managers.get('text_annotation_tool')
        arrow_annotation_tool = managers.get('arrow_annotation_tool')

        current_key = (roi_manager.current_study_uid,
                      roi_manager.current_series_uid,
                      roi_manager.current_instance_identifier)
        offset = self._app.annotation_clipboard.get_paste_offset(current_key)

        newly_created = []

        for roi_data in data.get('rois', []):
            new_roi = self.paste_roi(subwindow, managers, roi_data, offset)
            if new_roi:
                newly_created.append(new_roi.item)

        for meas_data in data.get('measurements', []):
            new_measurement = self.paste_measurement(subwindow, managers, meas_data, offset)
            if new_measurement:
                newly_created.append(new_measurement)

        for cross_data in data.get('crosshairs', []):
            new_crosshair = self.paste_crosshair(subwindow, managers, cross_data, offset)
            if new_crosshair:
                newly_created.append(new_crosshair)

        if text_annotation_tool:
            for text_data in data.get('text_annotations', []):
                new_text = self.paste_text_annotation(subwindow, managers, text_data, offset)
                if new_text:
                    newly_created.append(new_text)

        if arrow_annotation_tool:
            for arrow_data in data.get('arrow_annotations', []):
                new_arrow = self.paste_arrow_annotation(subwindow, managers, arrow_data, offset)
                if new_arrow:
                    newly_created.append(new_arrow)

        if subwindow.image_viewer and subwindow.image_viewer.scene:
            subwindow.image_viewer.scene.clearSelection()

        for item in newly_created:
            try:
                item.setSelected(True)
            except RuntimeError:
                pass

        if hasattr(subwindow, 'update_roi_list'):
            subwindow.update_roi_list()
        if subwindow.image_viewer and subwindow.image_viewer.scene:
            subwindow.image_viewer.scene.update()

        total_count = (len(data.get('rois', [])) + len(data.get('measurements', [])) +
                      len(data.get('crosshairs', [])) + len(data.get('text_annotations', [])) +
                      len(data.get('arrow_annotations', [])))
        self._app.main_window.update_status(f"Pasted {total_count} annotation(s)")

    def paste_roi(
        self,
        subwindow: SubWindowContainer,
        managers: dict[str, Any],
        roi_data: dict[str, Any],
        offset: QPointF,
    ) -> ROIItem | None:
        """
        Recreate an ROI from clipboard data.

        Args:
            subwindow: SubWindowContainer to paste into
            managers: Dictionary of managers for this subwindow
            roi_data: Serialized ROI data
            offset: QPointF offset to apply

        Returns:
            Created ROIItem or None
        """
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPen

        from tools.roi_manager import (
            ROIGraphicsEllipseItem,
            ROIGraphicsRectItem,
            ROIItem,
        )
        from utils.undo_redo import ROICommand

        if not subwindow.image_viewer or not subwindow.image_viewer.scene:
            return None

        roi_coordinator = managers['roi_coordinator']
        roi_manager = managers['roi_manager']

        shape_type = roi_data['shape_type']
        rect_data = roi_data['rect']
        pos_data = roi_data['position']
        pen_width = roi_data['pen_width']
        pen_color = roi_data['pen_color']

        new_pos = QPointF(pos_data['x'] + offset.x(), pos_data['y'] + offset.y())
        rect = QRectF(rect_data['x'], rect_data['y'], rect_data['width'], rect_data['height'])
        pen = QPen(QColor(*pen_color), pen_width)
        pen.setCosmetic(True)

        if shape_type == "ellipse":
            item = ROIGraphicsEllipseItem(rect)
        else:
            item = ROIGraphicsRectItem(rect)

        item.setPen(pen)
        item.setPos(new_pos)

        default_stats = None
        if 'visible_statistics' in roi_data:
            default_stats = set(roi_data['visible_statistics'])

        roi_item = ROIItem(shape_type, item, pen_width=pen_width, pen_color=pen_color,
                          default_visible_statistics=default_stats)

        item.setFlag(item.GraphicsItemFlag.ItemIsSelectable, True)
        item.setFlag(item.GraphicsItemFlag.ItemIsMovable, True)

        subwindow.image_viewer.scene.addItem(item)

        key = (roi_manager.current_study_uid,
               roi_manager.current_series_uid,
               roi_manager.current_instance_identifier)

        if key not in roi_manager.rois:
            roi_manager.rois[key] = []
        roi_manager.rois[key].append(roi_item)

        roi_item.on_moved_callback = lambda r=roi_item: roi_coordinator._on_roi_moved(r)

        command = ROICommand(
            roi_manager,
            "add",
            roi_item,
            subwindow.image_viewer.scene,
            roi_manager.current_study_uid,
            roi_manager.current_series_uid,
            roi_manager.current_instance_identifier,
            update_statistics_callback=roi_coordinator.update_roi_statistics_overlays
        )
        self._app.undo_redo_manager.execute_command(command)

        roi_coordinator.update_roi_statistics_overlays()

        return roi_item

    def paste_measurement(
        self,
        subwindow: SubWindowContainer,
        managers: dict[str, Any],
        meas_data: dict[str, Any],
        offset: QPointF,
    ) -> Any | None:
        """
        Recreate a measurement from clipboard data.

        Args:
            subwindow: SubWindowContainer to paste into
            managers: Dictionary of managers for this subwindow
            meas_data: Serialized measurement data
            offset: QPointF offset to apply

        Returns:
            Created ``MeasurementItem``, ``AngleMeasurementItem``, or None
        """
        from PySide6.QtCore import QLineF
        from PySide6.QtGui import QColor, QFont, QPen
        from PySide6.QtWidgets import QGraphicsLineItem

        from tools.angle_measurement_items import (
            AngleMeasurementItem,
            DraggableAngleMeasurementText,
        )
        from tools.measurement_tool import DraggableMeasurementText, MeasurementItem
        from utils.bundled_fonts import make_qfont
        from utils.undo_redo import MeasurementCommand

        if not subwindow.image_viewer or not subwindow.image_viewer.scene:
            return None

        measurement_tool = managers['measurement_tool']

        kind = meas_data.get("measurement_kind", "distance")
        if kind == "angle":
            p1 = QPointF(meas_data["p1"]["x"] + offset.x(), meas_data["p1"]["y"] + offset.y())
            p2 = QPointF(meas_data["p2"]["x"] + offset.x(), meas_data["p2"]["y"] + offset.y())
            p3 = QPointF(meas_data["p3"]["x"] + offset.x(), meas_data["p3"]["y"] + offset.y())
            toff = meas_data.get("text_offset_viewport") or {"x": 0.0, "y": -30.0}
            text_off = QPointF(float(toff["x"]), float(toff["y"]))

            if self._app.config_manager:
                line_thickness = self._app.config_manager.get_measurement_line_thickness()
                line_color = self._app.config_manager.get_measurement_line_color()
                font_size = self._app.config_manager.get_measurement_font_size()
                font_color = self._app.config_manager.get_measurement_font_color()
                font_family = self._app.config_manager.get_measurement_font_family()
                font_variant = self._app.config_manager.get_measurement_font_variant()
            else:
                line_thickness = 2
                line_color = (0, 255, 0)
                font_size = 14
                font_color = (255, 255, 0)
                font_family = "IBM Plex Sans"
                font_variant = "Bold"

            line_pen = QPen(QColor(*line_color), line_thickness)
            line_pen.setCosmetic(True)
            line1 = QGraphicsLineItem(QLineF(p1 - p2, QPointF(0, 0)))
            line2 = QGraphicsLineItem(QLineF(QPointF(0, 0), p3 - p2))
            line1.setPen(line_pen)
            line2.setPen(line_pen)

            draggable = DraggableAngleMeasurementText(None, lambda _o: None)
            draggable.setDefaultTextColor(QColor(*font_color))
            draggable.setFont(make_qfont(font_family, font_variant, font_size))
            draggable.setFlag(draggable.GraphicsItemFlag.ItemIgnoresTransformations, True)
            draggable.setFlag(draggable.GraphicsItemFlag.ItemIsMovable, True)
            draggable.setFlag(draggable.GraphicsItemFlag.ItemSendsGeometryChanges, True)
            draggable.setFlag(draggable.GraphicsItemFlag.ItemIsSelectable, True)

            angle_item = AngleMeasurementItem(p1, p2, p3, line1, line2, draggable)
            angle_item.text_offset_viewport = text_off
            draggable.measurement = angle_item

            scene = subwindow.image_viewer.scene
            scene.addItem(angle_item)
            angle_item.setZValue(150)
            scene.addItem(draggable)
            draggable.setZValue(151)
            angle_item.update_angle_geometry()

            key = (
                measurement_tool.current_study_uid,
                measurement_tool.current_series_uid,
                measurement_tool.current_instance_identifier,
            )
            if key not in measurement_tool.measurements:
                measurement_tool.measurements[key] = []
            measurement_tool.measurements[key].append(angle_item)

            command = MeasurementCommand(
                measurement_tool,
                "add",
                angle_item,
                scene,
                measurement_tool.current_study_uid,
                measurement_tool.current_series_uid,
                measurement_tool.current_instance_identifier,
            )
            self._app.undo_redo_manager.execute_command(command)
            return angle_item

        start = QPointF(meas_data['start_point']['x'] + offset.x(),
                       meas_data['start_point']['y'] + offset.y())
        end = QPointF(meas_data['end_point']['x'] + offset.x(),
                     meas_data['end_point']['y'] + offset.y())
        pixel_spacing = meas_data['pixel_spacing']

        if self._app.config_manager:
            line_thickness = self._app.config_manager.get_measurement_line_thickness()
            line_color = self._app.config_manager.get_measurement_line_color()
            font_size = self._app.config_manager.get_measurement_font_size()
            font_color = self._app.config_manager.get_measurement_font_color()
        else:
            line_thickness = 2
            line_color = (0, 255, 0)
            font_size = 14
            font_color = (255, 255, 0)

        line_pen = QPen(QColor(*line_color), line_thickness)
        line_pen.setCosmetic(True)
        line_item = QGraphicsLineItem(start.x(), start.y(), end.x(), end.y())
        line_item.setPen(line_pen)

        text_item = DraggableMeasurementText(None, lambda offset: None)
        text_item.setDefaultTextColor(QColor(*font_color))
        font = QFont("Arial", font_size)
        font.setBold(True)
        text_item.setFont(font)
        text_item.setFlag(text_item.GraphicsItemFlag.ItemIgnoresTransformations, True)
        text_item.setFlag(text_item.GraphicsItemFlag.ItemIsMovable, True)
        text_item.setFlag(text_item.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        text_item.setFlag(text_item.GraphicsItemFlag.ItemIsSelectable, True)

        measurement = MeasurementItem(start, end, line_item, text_item, pixel_spacing=pixel_spacing)
        text_item.measurement = measurement

        subwindow.image_viewer.scene.addItem(measurement)
        measurement.setZValue(150)
        text_item.setZValue(151)
        subwindow.image_viewer.scene.addItem(text_item)

        measurement.update_distance()

        key = (measurement_tool.current_study_uid,
               measurement_tool.current_series_uid,
               measurement_tool.current_instance_identifier)

        if key not in measurement_tool.measurements:
            measurement_tool.measurements[key] = []
        measurement_tool.measurements[key].append(measurement)

        command = MeasurementCommand(
            measurement_tool,
            "add",
            measurement,
            subwindow.image_viewer.scene,
            measurement_tool.current_study_uid,
            measurement_tool.current_series_uid,
            measurement_tool.current_instance_identifier
        )
        self._app.undo_redo_manager.execute_command(command)

        return measurement

    def paste_crosshair(
        self,
        subwindow: SubWindowContainer,
        managers: dict[str, Any],
        cross_data: dict[str, Any],
        offset: QPointF,
    ) -> CrosshairItem | None:
        """
        Recreate a crosshair from clipboard data.

        Args:
            subwindow: SubWindowContainer to paste into
            managers: Dictionary of managers for this subwindow
            cross_data: Serialized crosshair data
            offset: QPointF offset to apply

        Returns:
            Created CrosshairItem or None
        """
        from tools.crosshair_manager import CrosshairItem
        from utils.undo_redo import CrosshairCommand

        if not subwindow.image_viewer or not subwindow.image_viewer.scene:
            return None

        crosshair_manager = managers['crosshair_manager']

        pos = QPointF(cross_data['position']['x'] + offset.x(),
                     cross_data['position']['y'] + offset.y())
        pixel_value_str = cross_data['pixel_value_str']
        x_coord = cross_data['x_coord']
        y_coord = cross_data['y_coord']
        z_coord = cross_data['z_coord']
        text_offset_viewport = cross_data.get('text_offset_viewport', (5.0, 5.0))

        crosshair = CrosshairItem(
            pos,
            pixel_value_str,
            x_coord,
            y_coord,
            z_coord,
            self._app.config_manager,
            crosshair_manager.privacy_mode
        )

        crosshair.text_offset_viewport = text_offset_viewport

        subwindow.image_viewer.scene.addItem(crosshair)
        if crosshair.text_item:
            subwindow.image_viewer.scene.addItem(crosshair.text_item)
            if subwindow.image_viewer:
                crosshair.update_text_position(subwindow.image_viewer)

        key = (crosshair_manager.current_study_uid,
               crosshair_manager.current_series_uid,
               crosshair_manager.current_instance_identifier)

        if key not in crosshair_manager.crosshairs:
            crosshair_manager.crosshairs[key] = []
        crosshair_manager.crosshairs[key].append(crosshair)

        command = CrosshairCommand(
            crosshair_manager,
            "add",
            crosshair,
            subwindow.image_viewer.scene,
            crosshair_manager.current_study_uid,
            crosshair_manager.current_series_uid,
            crosshair_manager.current_instance_identifier
        )
        self._app.undo_redo_manager.execute_command(command)

        return crosshair

    def paste_text_annotation(
        self,
        subwindow: SubWindowContainer,
        managers: dict[str, Any],
        text_data: dict[str, Any],
        offset: QPointF,
    ) -> TextAnnotationItem | None:
        """
        Recreate a text annotation from clipboard data.

        Args:
            subwindow: SubWindowContainer to paste into
            managers: Dictionary of managers for this subwindow
            text_data: Serialized text annotation data
            offset: QPointF offset to apply

        Returns:
            Created TextAnnotationItem or None
        """
        from PySide6.QtGui import QColor, QFont

        from tools.text_annotation_tool import TextAnnotationItem
        from utils.undo_redo import TextAnnotationCommand

        if not subwindow.image_viewer or not subwindow.image_viewer.scene:
            return None

        text_annotation_tool = managers.get('text_annotation_tool')
        if not text_annotation_tool:
            return None

        text = text_data.get('text', '')
        pos = QPointF(text_data['position']['x'] + offset.x(),
                     text_data['position']['y'] + offset.y())
        font_size = text_data.get('font_size', 12)
        color_data = text_data.get('color', {'r': 255, 'g': 255, 'b': 0})
        color = QColor(color_data['r'], color_data['g'], color_data['b'])

        text_item = TextAnnotationItem(text, self._app.config_manager, on_editing_finished=None)
        text_item.setPos(pos)
        text_item.setDefaultTextColor(color)
        font = QFont("Arial", font_size)
        font.setBold(True)
        text_item.setFont(font)

        subwindow.image_viewer.scene.addItem(text_item)
        text_item.setZValue(160)

        key = (text_annotation_tool.current_study_uid,
               text_annotation_tool.current_series_uid,
               text_annotation_tool.current_instance_identifier)

        if key not in text_annotation_tool.annotations:
            text_annotation_tool.annotations[key] = []
        text_annotation_tool.annotations[key].append(text_item)

        command = TextAnnotationCommand(
            text_annotation_tool,
            "add",
            text_item,
            subwindow.image_viewer.scene,
            text_annotation_tool.current_study_uid,
            text_annotation_tool.current_series_uid,
            text_annotation_tool.current_instance_identifier
        )
        self._app.undo_redo_manager.execute_command(command)

        return text_item

    def paste_arrow_annotation(
        self,
        subwindow: SubWindowContainer,
        managers: dict[str, Any],
        arrow_data: dict[str, Any],
        offset: QPointF,
    ) -> ArrowAnnotationItem | None:
        """
        Recreate an arrow annotation from clipboard data.

        Args:
            subwindow: SubWindowContainer to paste into
            managers: Dictionary of managers for this subwindow
            arrow_data: Serialized arrow annotation data
            offset: QPointF offset to apply

        Returns:
            Created ArrowAnnotationItem or None
        """
        from PySide6.QtCore import QLineF, QPointF
        from PySide6.QtGui import QColor, QPen
        from PySide6.QtWidgets import QGraphicsLineItem

        from tools.arrow_annotation_tool import ArrowAnnotationItem
        from utils.undo_redo import ArrowAnnotationCommand

        if not subwindow.image_viewer or not subwindow.image_viewer.scene:
            return None

        arrow_annotation_tool = managers.get('arrow_annotation_tool')
        if not arrow_annotation_tool:
            return None

        start = QPointF(arrow_data['start_point']['x'] + offset.x(),
                       arrow_data['start_point']['y'] + offset.y())
        end = QPointF(arrow_data['end_point']['x'] + offset.x(),
                     arrow_data['end_point']['y'] + offset.y())
        color_data = arrow_data.get('color', {'r': 255, 'g': 255, 'b': 0})
        color = QColor(color_data['r'], color_data['g'], color_data['b'])

        arrow_size = self._app.config_manager.get_arrow_annotation_size() if self._app.config_manager else 6
        from tools.arrow_annotation_tool import (
            ARROWHEAD_SIZE_MULTIPLIER,
            ArrowHeadItem,
            _line_end_shortened,
        )
        arrowhead_size = arrow_size * ARROWHEAD_SIZE_MULTIPLIER

        relative_end = end - start
        line_end = _line_end_shortened(relative_end)
        line = QLineF(QPointF(0, 0), line_end)
        line_item = QGraphicsLineItem(line)
        pen = QPen(color, arrow_size)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        line_item.setPen(pen)
        line_item.setZValue(160)

        arrowhead = ArrowHeadItem(QPointF(0, 0), relative_end, color, arrowhead_size)
        arrow_item = ArrowAnnotationItem(start, end, line_item, arrowhead, color)
        arrow_item.setPos(start)

        subwindow.image_viewer.scene.addItem(arrow_item)

        view = subwindow.image_viewer
        arrow_item.update_line_end_for_view_scale(view)

        key = (arrow_annotation_tool.current_study_uid,
               arrow_annotation_tool.current_series_uid,
               arrow_annotation_tool.current_instance_identifier)

        if key not in arrow_annotation_tool.arrows:
            arrow_annotation_tool.arrows[key] = []
        arrow_annotation_tool.arrows[key].append(arrow_item)

        arrow_coordinator = managers.get('arrow_annotation_coordinator')
        if arrow_coordinator and hasattr(arrow_coordinator, '_on_arrow_moved'):
            arrow_item.on_moved_callback = arrow_coordinator._on_arrow_moved

        command = ArrowAnnotationCommand(
            arrow_annotation_tool,
            "add",
            arrow_item,
            subwindow.image_viewer.scene,
            arrow_annotation_tool.current_study_uid,
            arrow_annotation_tool.current_series_uid,
            arrow_annotation_tool.current_instance_identifier
        )
        self._app.undo_redo_manager.execute_command(command)

        return arrow_item
