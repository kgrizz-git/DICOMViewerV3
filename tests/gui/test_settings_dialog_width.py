"""Long paths must not widen the Settings dialog past its window."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QScrollArea

from gui.dialogs.settings_dialog import SettingsDialog
from utils.config_manager import ConfigManager


def _content_min_width(config_dir: Path) -> int:
    dialog = SettingsDialog(ConfigManager(config_dir=config_dir))
    try:
        scroll = dialog.findChild(QScrollArea)
        assert scroll is not None
        inner = scroll.widget()
        assert inner is not None
        return inner.minimumSizeHint().width()
    finally:
        dialog.deleteLater()


def test_path_length_does_not_change_the_dialog_width(qapp, tmp_path: Path) -> None:
    _ = qapp
    short = tmp_path / "c"
    deep = tmp_path.joinpath(*(["long_folder_name"] * 4))
    short.mkdir()
    deep.mkdir(parents=True)
    # The old wrapped QLabel could not break at Windows-style "\" separators,
    # so a long path forced its full width and widened the Settings dialog.
    # Qt wraps "/" on POSIX, so this equality check is a Windows regression
    # guard there; the shortened path still stays under the legacy MAX_PATH limit.
    assert _content_min_width(deep) == _content_min_width(short)


def test_section_headings_are_bold_and_larger_than_their_contents(
    qapp, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QGroupBox, QWidget

    _ = qapp
    dialog = SettingsDialog(ConfigManager(config_dir=tmp_path))
    try:
        group = next(g for g in dialog.findChildren(QGroupBox) if g.title() == "Toolbar")
        group.ensurePolished()
        assert group.font().bold()
        assert group.font().pointSizeF() > dialog.font().pointSizeF()
        children = group.findChildren(QWidget)
        assert children
        for widget in children:
            widget.ensurePolished()
            assert not widget.font().bold()
    finally:
        dialog.deleteLater()
