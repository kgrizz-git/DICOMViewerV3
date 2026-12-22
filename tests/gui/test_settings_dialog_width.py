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
    deep = tmp_path.joinpath(*(["a_rather_long_folder_name"] * 8))
    short.mkdir()
    deep.mkdir(parents=True)
    # Path labels used to force their full unwrapped width (a path has no
    # spaces to wrap at), cutting off the right side of the dialog.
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
