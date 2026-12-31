"""Intended-use wording shown by the startup disclaimer and the About dialog.

Keep it in step with README.md, user-docs/USER_GUIDE.md, and
dev-docs/RELEASE_NOTES_TEMPLATE.md. Raise ``DISCLAIMER_VERSION`` when the meaning
changes, so users who hid the startup disclaimer see the new wording once.
"""

from __future__ import annotations

DISCLAIMER_VERSION = 2

INTENDED_USE_HEADLINE = "Not for diagnostic use"

INTENDED_USE_PARAGRAPHS = (
    "This DICOM viewer is for research, educational, and workflow use only. It is not "
    "intended for clinical diagnosis or treatment.",
    "It has not been cleared or approved by the FDA or any other regulator. Images must be "
    "interpreted by qualified professionals using cleared diagnostic devices.",
    "Check measurements and automated QA results independently before you rely on them.",
)
