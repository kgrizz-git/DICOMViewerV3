"""
Application name and version (semantic versioning).

This module is the single source of truth for the Radish DICOM Viewer application
version. Update __version__ when releasing; use the same value for Git tags (with
a "v" prefix, e.g. v3.0.0).

See dev-docs/info/SEMANTIC_VERSIONING_GUIDE.md for version increment rules.
"""

# Name shown in the window title, About, and generated reports. Settings and
# credentials keep the older DICOMViewerV3 name on disk; see ConfigManager.
APP_NAME = "Radish DICOM Viewer"

__version__ = "0.5.0-beta.3"
