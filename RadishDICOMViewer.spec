# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec file for Radish DICOM Viewer
#
# This file configures how PyInstaller builds the executable for the Radish DICOM Viewer application.
# 
# Usage:
#   pyinstaller RadishDICOMViewer.spec
#
# The executable will be created in the dist/ directory.
#
# For detailed build instructions, see dev-docs/info/BUILDING_EXECUTABLES.md

import os
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

block_cipher = None

# macOS: UPX-packed Mach-O binaries often break or complicate codesign, stapling, and notarization.
# Windows/Linux: keep UPX enabled when the tool is installed (smaller on-disk layout).
IS_DARWIN = sys.platform == "darwin"
USE_UPX = not IS_DARWIN

# Load application version from single source of truth (used for macOS bundle and consistency)
# Use SPECPATH (PyInstaller provides this) or fall back to current working directory
spec_root = Path(SPECPATH if 'SPECPATH' in dir() else os.getcwd())
sys.path.insert(0, str(spec_root))
sys.path.insert(0, str(spec_root / "scripts"))
from pyinstaller_exclude_lists import (
    BUILD_ONLY_PACKAGE_EXCLUDES,
    MATPLOTLIB_BACKEND_AND_WRITER_EXCLUDES,
    PIL_TK_RELATED_EXCLUDES,
    READLINE_EXCLUDES,
    is_qt_virtual_keyboard_entry,
)
from src.version import __version__ as _app_version

# Apple requires period-separated integers in the bundle version keys, so drop
# any pre-release/build suffix there; the About dialog shows the full version.
_bundle_version = re.split(r'[-+]', _app_version, maxsplit=1)[0]

# Construct absolute path to main.py
# PyInstaller is run from the project root directory
# Use os.getcwd() to get the current working directory (project root)
cwd = os.getcwd()
project_root = Path(cwd).resolve()

# Build absolute paths
src_dir = project_root / 'src'
main_py = src_dir / 'main.py'

# Convert to absolute path strings
main_py_abs = str(main_py.resolve())
src_dir_abs = str(src_dir.resolve())

# `python-gdcm` ships its Python bindings plus native GDCM libraries and XML dictionaries in the
# `_gdcm` package. Collect from the installed wheel; do not hard-code platform-specific filenames.
_GDCM_BINARIES = collect_dynamic_libs('_gdcm')
_GDCM_DATA = collect_data_files('_gdcm', include_py_files=False)
# `decoder_fixture_smoke` reports the selected decoder package version from installed metadata.
# Preserve the selected wheel's metadata in frozen builds so the report is evidence, not "unknown".
_GDCM_METADATA = copy_metadata('python-gdcm')

a = Analysis(
    [main_py_abs],
    pathex=[src_dir_abs],
    binaries=_GDCM_BINARIES,
    datas=[
        ('resources', 'resources'),  # Include resources directory (images, etc.)
        (
            'src/utils/privacy/structural_event_schema_v1.json',
            'utils/privacy',
        ),
    ] + _GDCM_DATA + _GDCM_METADATA,
    hiddenimports=[
        # Application modules - explicitly include all submodules
        'gui',
        'gui.main_window',
        'gui.dialogs',
        'gui.dialogs.file_dialog',
        'gui.dialogs.settings_dialog',
        'gui.dialogs.tag_viewer_dialog',
        'gui.dialogs.overlay_config_dialog',
        'gui.dialogs.annotation_options_dialog',
        'gui.dialogs.export_dialog',
        'gui.dialogs.tag_export_dialog',
        'gui.dialogs.tag_edit_dialog',
        'gui.dialogs.histogram_dialog',
        'gui.dialogs.about_this_file_dialog',
        'gui.dialogs.disclaimer_dialog',
        'gui.dialogs.edit_recent_list_dialog',
        'gui.dialogs.overlay_settings_dialog',
        'gui.dialogs.quick_start_guide_dialog',
        'gui.image_viewer',
        'gui.multi_window_layout',
        'gui.sub_window_container',
        'gui.metadata_panel',
        'gui.window_level_controls',
        'gui.roi_statistics_panel',
        'gui.roi_list_panel',
        'gui.slice_navigator',
        'gui.series_navigator',
        'gui.zoom_display_widget',
        'gui.cine_player',
        'gui.cine_controls_widget',
        'gui.intensity_projection_controls_widget',
        'gui.overlay_manager',
        'gui.overlay_coordinator',
        'gui.roi_coordinator',
        'gui.measurement_coordinator',
        'gui.crosshair_coordinator',
        'gui.dialog_coordinator',
        'gui.mouse_mode_handler',
        'gui.keyboard_event_handler',
        'gui.magnifier_widget',
        'core',
        'core.dicom_loader',
        'core.dicom_organizer',
        'core.dicom_parser',
        'core.dicom_processor',
        'core.dicom_editor',
        'core.tag_edit_history',
        'gui.view_state_manager',
        'gui.file_operations_handler',
        'gui.slice_display_manager',
        'core.slice_grouping',
        'core.multiframe_handler',
        'core.key_object_handler',
        'core.presentation_state_handler',
        # Loaded with importlib.import_module(), which PyInstaller cannot follow.
        # Guarded by tests/test_pyinstaller_dynamic_imports.py.
        'core.loading_pipeline_async',
        'core.loader_worker',
        'core.roi_export_service',
        'core.roi_export_txt',
        'core.roi_export_csv',
        'core.roi_export_xlsx',
        'tools',
        'tools.roi_manager',
        'tools.measurement_tool',
        'tools.crosshair_manager',
        'tools.annotation_manager',
        'tools.histogram_widget',
        'utils',
        'utils.config_manager',
        'utils.dicom_utils',
        'utils.dicom_anonymizer',
        'utils.image_utils',
        'utils.undo_redo',
        # Core DICOM libraries
        'pydicom',
        'pydicom.encoders',
        'pydicom.tag',
        'pydicom.datadict',
        'pydicom.dataelem',
        'pydicom.uid',
        'pydicom.multival',
        'pydicom.errors',
        'pydicom.dataset',
        # Note: pydicom.decoders doesn't exist as a separate module
        # `python-gdcm` bundles its GDCM libraries in `_gdcm`; see collected wheel contents above.
        # Note: pydicom.encoders.pylibjpeg doesn't exist - pylibjpeg is used via pydicom's plugin system
        # Image processing
        'numpy',
        'PIL',
        # Tk/PIL.ImageTk not used (Qt UI + matplotlib qtagg only); PIL.Image stays for I/O;
        # PIL.ImageTk / PIL._tkinter_finder are in excludes (see pyinstaller_exclude_lists).
        'PIL.Image',
        # Plotting
        'matplotlib',
        # Histogram uses Qt6 canvas (see src/tools/histogram_widget.py); align with runtime, not qt5agg.
        'matplotlib.backends.backend_qtagg',
        # Excel export
        'openpyxl',
        # Compressed DICOM support - these are plugins used by pydicom
        'pylibjpeg',
        'openjpeg',  # JPEG 2000 support (from pylibjpeg-openjpeg)
        'rle',  # RLE support (from pylibjpeg-rle)
        'gdcm',  # Classic JPEG handler (from python-gdcm)
        '_gdcm',
        '_gdcm.gdcmswig',
        'jpeg_ls',  # JPEG-LS codec (from pyjpegls)
        '_CharLS',  # JPEG-LS C extension (from pyjpegls)
        # Qt/PySide6 modules
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtOpenGL',
        'version',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=(
        # The other exclude names live in scripts/pyinstaller_exclude_lists.py
        # (single source; audited by tests/test_pyinstaller_exclude_audit.py).
        [
            # Test packages (never needed at runtime; verified not imported from src/).
            'matplotlib.tests',
            'numpy.tests',
            'PIL.tests',
            'pydicom.tests',
            'scipy.tests',
            'skimage.tests',
            'openpyxl.tests',
            # pylinac / imaging stack (direct or transitive); tests never needed frozen
            'pylinac.tests',
            'imageio.tests',
            'pandas.tests',
        ]
        + list(PIL_TK_RELATED_EXCLUDES)
        + list(MATPLOTLIB_BACKEND_AND_WRITER_EXCLUDES)
        + list(READLINE_EXCLUDES)
        + list(BUILD_ONLY_PACKAGE_EXCLUDES)
    ),
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Phase 3 (FFMPEG_REPLACEMENT_PLAN): drop GPL wheel binaries from hook-imageio_ffmpeg;
# bundle our staged LGPL CLI under ffmpeg/ for resolve_ffmpeg_exe() (sys._MEIPASS/ffmpeg/).
def _entry_mentions_imageio_ffmpeg_binaries(entry) -> bool:
    for part in entry[:2]:
        normalized = str(part).replace("\\", "/").lower()
        if "imageio_ffmpeg" in normalized and "binaries" in normalized:
            return True
    return False


a.datas = [entry for entry in a.datas if not _entry_mentions_imageio_ffmpeg_binaries(entry)]
a.binaries = [
    entry for entry in a.binaries if not _entry_mentions_imageio_ffmpeg_binaries(entry)
]

# Drop the GPL-only Qt Virtual Keyboard: its input plugin, libraries, and macOS frameworks.
a.datas = [entry for entry in a.datas if not is_qt_virtual_keyboard_entry(entry)]
a.binaries = [entry for entry in a.binaries if not is_qt_virtual_keyboard_entry(entry)]

# Add a license text for every packaged component. CI builds stop if one is missing;
# a local environment can hold extra packages, so there it is only a warning.
from collect_bundled_licenses import LicenseCollectionError, collect_license_entries

try:
    a.datas += collect_license_entries(
        [*a.pure, *a.binaries, *a.datas],
        repo_root=project_root,
        work_dir=project_root / "build" / "third-party-licenses",
    )
except LicenseCollectionError as _license_failure:
    if os.environ.get("CI"):
        raise SystemExit(str(_license_failure)) from None
    print(f"WARNING: do not distribute this build. {_license_failure}", file=sys.stderr)

# Package a copy of VTK's text library without its "Arial" font, whose license bars
# charging for copies. This comes before Mac signing, and after the license step, which
# needs the installed library's path.
from blank_vtk_font import blank_font_in_binaries

a.binaries = blank_font_in_binaries(a.binaries, project_root / "build" / "vtk-without-arial")

from build_lgpl_ffmpeg import pyinstaller_binary_entry, pyinstaller_data_entry

_ffmpeg_exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
_staged_lgpl_dir = project_root / "build" / "ffmpeg-lgpl"
_staged_lgpl_ffmpeg = _staged_lgpl_dir / _ffmpeg_exe_name
if _staged_lgpl_ffmpeg.is_file():
    # BINARY so macOS codesign sees the Mach-O under Contents/Frameworks. Licenses stay DATA.
    a.binaries.append(
        pyinstaller_binary_entry(_staged_lgpl_ffmpeg, f"ffmpeg/{_ffmpeg_exe_name}")
    )
# Phase 4: ship LGPL texts and build manifest beside the bundled CLI when staged (optional for local zero-binary freezes).
for _staged_name in (
    "COPYING.LGPLv2.1",
    "COPYING.LGPLv3",
    "ffmpeg-lgpl-build-manifest.txt",
):
    _staged_sidecar = _staged_lgpl_dir / _staged_name
    if _staged_sidecar.is_file():
        a.datas.append(pyinstaller_data_entry(_staged_sidecar, f"ffmpeg/{_staged_name}"))

_FFMPEG_UPX_EXCLUDE = ("ffmpeg", "ffmpeg.exe")

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # Don't bundle binaries in the exe (needed for .app bundle on macOS)
    name='RadishDICOMViewer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=USE_UPX,  # False on macOS for signing/notarization; True elsewhere if UPX is installed
    console=False,  # Set to True for debugging (shows console window), False for windowed app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/icons/app-icon.ico',  # Windows icon
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=USE_UPX,
    upx_exclude=list(_FFMPEG_UPX_EXCLUDE),
    name='RadishDICOMViewer',
)

# For macOS, create a proper .app bundle
# This will create RadishDICOMViewer.app on macOS
# On Windows/Linux, this step is ignored and the COLLECT output is used
app = BUNDLE(
    coll,
    name='RadishDICOMViewer.app',
    icon='resources/icons/app-icon.icns',  # macOS icon
    # Unchanged by the rename to Radish DICOM Viewer: macOS ties Keychain access and
    # privacy permissions to this identifier.
    bundle_identifier='com.dicomviewer.v3',
    info_plist={
        'NSPrincipalClass': 'NSApplication',
        'NSHighResolutionCapable': 'True',
        'CFBundleName': 'Radish',
        'CFBundleDisplayName': 'Radish DICOM Viewer',
        'CFBundleShortVersionString': _bundle_version,
        'CFBundleVersion': _bundle_version,
        'CFBundleGetInfoString': f'Radish DICOM Viewer {_app_version}',
        'CFBundleIconFile': 'app-icon',  # Icon name without .icns extension
    },
)
