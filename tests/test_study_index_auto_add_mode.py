"""The study-index auto-add choice can be reset to "ask each time"."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gui.privacy_storage_settings import PrivacyStorageSettingsPanel
from utils.config_manager import ConfigManager


def _config(tmp_path: Path) -> ConfigManager:
    return ConfigManager(config_dir=tmp_path)


def _select(panel: PrivacyStorageSettingsPanel, mode: str) -> None:
    combo = panel.study_index_auto_add_mode
    combo.setCurrentIndex(combo.findData(mode))


@pytest.mark.parametrize("recorded", ["always", "never"])
def test_ask_forgets_a_recorded_choice_and_prompts_again(
    tmp_path: Path, recorded: str
) -> None:
    config = _config(tmp_path)
    assert config.set_study_index_auto_add_mode(recorded) is True
    assert config.needs_study_index_auto_add_consent() is False

    assert config.set_study_index_auto_add_mode("ask") is True
    assert config.get_study_index_auto_add_mode() == "ask"
    assert config.needs_study_index_auto_add_consent() is True
    assert config.get_study_index_auto_add_on_open() is False

    reloaded = _config(tmp_path)
    assert reloaded.needs_study_index_auto_add_consent() is True
    # Not mistaken for a pre-consent config, which shows an upgrade notice.
    assert reloaded.is_study_index_auto_add_consent_migration() is False


def test_unknown_mode_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        _config(tmp_path).set_study_index_auto_add_mode("sometimes")


def test_failed_save_keeps_the_previous_choice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    config.set_study_index_auto_add_mode("always")
    monkeypatch.setattr(config, "save_config", lambda: False)
    assert config.set_study_index_auto_add_mode("ask") is False
    assert config.get_study_index_auto_add_mode() == "always"


def test_failed_ask_save_does_not_create_consent_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    config.config.pop("study_index_auto_add_consent", None)
    monkeypatch.setattr(config, "save_config", lambda: False)
    assert config.set_study_index_auto_add_mode("ask") is False
    assert "study_index_auto_add_consent" not in config.config
    assert config.get_study_index_auto_add_mode() == "ask"


def test_failed_ask_save_restores_explicit_none_consent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    config.config["study_index_auto_add_consent"] = None
    monkeypatch.setattr(config, "save_config", lambda: False)
    assert config.set_study_index_auto_add_mode("ask") is False
    assert "study_index_auto_add_consent" in config.config
    assert config.config["study_index_auto_add_consent"] is None


@pytest.mark.parametrize("mode", ["ask", "always", "never"])
def test_saved_mode_clears_legacy_migration_state(tmp_path: Path, mode: str) -> None:
    config_path = tmp_path / "dicom_viewer_config.json"
    config_path.write_text(
        json.dumps({"study_index_auto_add_on_open": True}), encoding="utf-8"
    )
    config = _config(tmp_path)
    assert config.is_study_index_auto_add_consent_migration() is True
    assert config.set_study_index_auto_add_mode(mode) is True
    assert config.is_study_index_auto_add_consent_migration() is False


def test_failed_ask_save_preserves_legacy_migration_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path = tmp_path / "dicom_viewer_config.json"
    config_path.write_text(
        json.dumps({"study_index_auto_add_on_open": True}), encoding="utf-8"
    )
    config = _config(tmp_path)
    assert config.is_study_index_auto_add_consent_migration() is True
    monkeypatch.setattr(config, "save_config", lambda: False)
    assert config.set_study_index_auto_add_mode("ask") is False
    assert config.is_study_index_auto_add_consent_migration() is True


def test_settings_panel_resets_to_ask(qapp, tmp_path: Path) -> None:
    _ = qapp
    config = _config(tmp_path)
    config.set_study_index_auto_add_mode("never")
    panel = PrivacyStorageSettingsPanel(config)
    assert panel.study_index_auto_add_mode.currentData() == "never"
    _select(panel, "ask")
    assert panel.apply() is True
    assert config.needs_study_index_auto_add_consent() is True


def test_saving_other_settings_does_not_answer_the_prompt(qapp, tmp_path: Path) -> None:
    """Clicking OK in Settings used to record "never" for an unanswered prompt."""
    _ = qapp
    config = _config(tmp_path)
    assert config.get_study_index_auto_add_mode() == "ask"
    panel = PrivacyStorageSettingsPanel(config)
    panel.diagnostics_enabled.setChecked(not panel.diagnostics_enabled.isChecked())
    assert panel.apply() is True
    assert config.needs_study_index_auto_add_consent() is True
    saved = json.loads((tmp_path / "dicom_viewer_config.json").read_text(encoding="utf-8"))
    assert saved.get("study_index_auto_add_consent") is None
