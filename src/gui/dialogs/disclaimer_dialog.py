"""
Disclaimer Dialog

This module provides a disclaimer dialog that must be accepted before using the application.
The dialog also links to the privacy policy before a study is opened.

Inputs:
    - User launches application or selects Help → Disclaimer

Outputs:
    - User acceptance or cancellation
    - Preference to not show in future
    - Opens the bundled privacy policy, or the GitHub copy, when that link is clicked

Requirements:
    - PySide6 for dialog components
"""


import html

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from utils.config_manager import ConfigManager
from utils.doc_urls import privacy_policy_url
from utils.intended_use import INTENDED_USE_HEADLINE, INTENDED_USE_PARAGRAPHS


class DisclaimerDialog(QDialog):
    """
    Disclaimer dialog that must be accepted before using the application.

    Features:
    - Shows disclaimer message
    - Links to the privacy policy
    - "I accept" and "Exit" buttons
    - "Do not show in the future" checkbox
    """

    def __init__(self, config_manager: ConfigManager, parent: QDialog | None = None, force_show: bool = False):
        """
        Initialize the disclaimer dialog.

        Args:
            config_manager: ConfigManager instance for storing preference
            parent: Parent widget
            force_show: If True, always show dialog regardless of preference
        """
        super().__init__(parent)

        self.config_manager = config_manager
        self.force_show = force_show
        self.dont_show_again = False
        # Store initial config state to detect if user changed it
        self.initial_config_state = config_manager.get_disclaimer_accepted()

        self.setWindowTitle("Disclaimer")
        self.setModal(True)
        self.resize(540, 360)

        self._create_ui()

    def _create_ui(self) -> None:
        """Create the UI components."""
        layout = QVBoxLayout(self)

        # Disclaimer message
        disclaimer_label = QLabel(f"DISCLAIMER: {INTENDED_USE_HEADLINE}")
        disclaimer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        disclaimer_label.setWordWrap(True)
        # Make the text bold and larger
        font = disclaimer_label.font()
        font.setPointSize(12)
        font.setBold(True)
        disclaimer_label.setFont(font)
        layout.addWidget(disclaimer_label)

        self.details_label = QLabel("\n\n".join(INTENDED_USE_PARAGRAPHS))
        self.details_label.setWordWrap(True)
        layout.addWidget(self.details_label)

        # Privacy policy link, shown before a study is opened.
        privacy_href = html.escape(privacy_policy_url(), quote=True)
        self.privacy_link = QLabel(
            f'<a href="{privacy_href}">Privacy policy</a>'
        )
        self.privacy_link.setTextFormat(Qt.TextFormat.RichText)
        self.privacy_link.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        self.privacy_link.setOpenExternalLinks(False)
        self.privacy_link.linkActivated.connect(self._open_privacy_policy)
        layout.addWidget(self.privacy_link)

        layout.addStretch()

        # "Do not show in the future" checkbox
        self.dont_show_checkbox = QCheckBox("Do not show in the future")
        # Initialize checkbox state from config when force_show is True
        if self.force_show:
            self.dont_show_checkbox.setChecked(self.config_manager.get_disclaimer_accepted())
        else:
            self.dont_show_checkbox.setChecked(False)
        # Connect checkbox to update config in real-time
        self.dont_show_checkbox.toggled.connect(self._on_checkbox_toggled)
        layout.addWidget(self.dont_show_checkbox)

        # Buttons in horizontal layout to control order
        button_layout = QHBoxLayout()
        button_layout.addStretch()  # Push buttons to the right

        # I accept button (left)
        self.accept_button = QPushButton("I accept")
        self.accept_button.setDefault(True)
        self.accept_button.clicked.connect(self._on_accept)
        button_layout.addWidget(self.accept_button)

        # Exit button (right)
        self.exit_button = QPushButton("Exit")
        self.exit_button.clicked.connect(self._on_exit)
        button_layout.addWidget(self.exit_button)

        layout.addLayout(button_layout)

    def _open_privacy_policy(self, url: str) -> None:
        """
        Open the privacy policy in the desktop handler for http, https, or file URLs.

        Args:
            url: Link target from the privacy-policy label
        """
        parsed = QUrl(url)
        if parsed.scheme() in ("http", "https", "file"):
            QDesktopServices.openUrl(parsed)

    def _on_checkbox_toggled(self, checked: bool) -> None:
        """
        Handle checkbox toggle - update config immediately.

        Args:
            checked: True if checkbox is checked, False otherwise
        """
        self.config_manager.set_disclaimer_accepted(checked)

    def _on_exit(self) -> None:
        """Handle exit button click - clear config and exit."""
        # If opened from Help menu (force_show=True), show confirmation dialog
        if self.force_show:
            # Show confirmation dialog
            reply = QMessageBox.question(
                self,
                "Exit Application",
                "Are you sure? Application will exit. You may lose unsaved changes.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )

            if reply == QMessageBox.StandardButton.Yes:
                # User confirmed exit - clear flag and exit application
                self.config_manager.set_disclaimer_accepted(False)
                # Exit the application
                app = QApplication.instance()
                if app:
                    app.quit()
            else:
                # User cancelled (No) - return to disclaimer dialog (don't close it)
                return
        else:
            # Normal startup disclaimer - clear flag and reject (which will exit app)
            # Always clear the "do not show" flag when user clicks Exit
            # This ensures the disclaimer will always show at next launch
            self.config_manager.set_disclaimer_accepted(False)
            self.reject()

    def _on_accept(self) -> None:
        """Handle accept button click."""
        self.dont_show_again = self.dont_show_checkbox.isChecked()
        # Config is already updated via checkbox signal, but ensure it's saved
        if self.dont_show_again:
            self.config_manager.set_disclaimer_accepted(True)
        else:
            self.config_manager.set_disclaimer_accepted(False)
        self.accept()

    def should_show(self) -> bool:
        """
        Check if the disclaimer should be shown based on configuration.

        Returns:
            True if dialog should be shown, False otherwise
        """
        if self.force_show:
            return True
        return not self.config_manager.get_disclaimer_accepted()

    @staticmethod
    def show_disclaimer(config_manager: ConfigManager, parent=None, force_show: bool = False) -> bool:
        """
        Show the disclaimer dialog and handle user response.

        Args:
            config_manager: ConfigManager instance
            parent: Parent widget
            force_show: If True, always show dialog regardless of preference

        Returns:
            True if user accepted, False if cancelled
        """
        # If not forcing show, check if we should skip
        if not force_show and config_manager.get_disclaimer_accepted():
            return True

        dialog = DisclaimerDialog(config_manager, parent, force_show=force_show)
        result = dialog.exec()

        if result == QDialog.DialogCode.Accepted:
            # User accepted
            if dialog.dont_show_again:
                config_manager.set_disclaimer_accepted(True)
            return True
        else:
            # User cancelled
            return False
