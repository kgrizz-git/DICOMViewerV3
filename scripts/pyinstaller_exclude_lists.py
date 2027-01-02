# pyinstaller_exclude_lists.py
#
# Single source of truth for PyInstaller `Analysis.excludes` entries that are
# easy to get wrong (PIL Tk helpers, matplotlib backends / writers, readline,
# packages that only the build has), and for the collected Qt files the spec drops
# after analysis (Qt Virtual Keyboard).
# Imported by RadishDICOMViewer.spec (scripts/ is on sys.path) and audited by
# tests/test_pyinstaller_exclude_audit.py against src/ (and tests/) imports
# (matplotlib backends, PIL Tk helpers, readline, build-only packages).

"""Shared PyInstaller exclude module name lists for RadishDICOMViewer.spec."""

# Pillow: Qt UI only; no Tk PhotoImage. Excluding these modules keeps tkinter out of the
# bundle without touching PIL.Image / codecs (verified no tk/ImageTk/_tkinter/tkagg in src/ or tests/).
PIL_TK_RELATED_EXCLUDES: tuple[str, ...] = (
    "PIL.ImageTk",
    "PIL._tkinter_finder",
)

# Matplotlib: app uses FigureCanvasQTAgg / backend_qtagg only (histogram_widget).
# Excluding other Qt/cairo backends and file writers is safe only while no code
# calls savefig to pdf/svg/ps/etc. or forces a different backend.
MATPLOTLIB_BACKEND_AND_WRITER_EXCLUDES: tuple[str, ...] = (
    "matplotlib.backends.backend_tkagg",
    "matplotlib.backends.backend_wxagg",
    "matplotlib.backends.backend_gtk3agg",
    "matplotlib.backends.backend_gtk4agg",
    "matplotlib.backends.backend_webagg",
    "matplotlib.backends.backend_webagg_core",
    "matplotlib.backends.backend_nbagg",
    "matplotlib.backends.backend_qt5agg",
    "matplotlib.backends.backend_qt4agg",
    "matplotlib.backends.backend_qtcairo",
    "matplotlib.backends.backend_pdf",
    "matplotlib.backends.backend_svg",
    "matplotlib.backends.backend_ps",
    "matplotlib.backends.backend_pgf",
    "matplotlib.backends.backend_cairo",
)

# Python's optional ``readline`` module edits lines in a text terminal, which a windowed
# app never shows. On Linux it links GNU Readline (GPL-3.0), and PyInstaller copies that
# library from the build machine. Nothing else in the app links it, and the standard
# library modules that import it (cmd, code, pdb, rlcompleter, site) work without it.
READLINE_EXCLUDES: tuple[str, ...] = ("readline",)

# Packages that only the build has, from requirements-build.txt and requirements-docs.txt
# or the runner. PyInstaller packages them because a library the app uses has an optional
# import of each: openpyxl, tifffile, and fontTools (lxml), requests and Pygments
# (chardet), pyparsing's diagram module (jinja2, markupsafe), tabulate (wcwidth), pytest
# (argcomplete, tomli), and cffi (setuptools). On Windows, zoneinfo brings in tzdata, the
# list of named time zones; the viewer uses none. All of them work without, as they do in
# an environment installed from requirements.txt alone.
BUILD_ONLY_PACKAGE_EXCLUDES: tuple[str, ...] = (
    "_distutils_hack",
    "argcomplete",
    "chardet",
    "jinja2",
    "lxml",
    "markupsafe",
    "pkg_resources",
    "setuptools",
    "tomli",
    "tzdata",
    "wcwidth",
)

# Qt Virtual Keyboard is GPL-3.0 or commercial only, unlike the LGPL Qt modules the app
# uses. PyInstaller's PySide6.QtGui hook collects every ``platforminputcontexts`` plugin,
# and one of them pulls in the keyboard libraries. The app never enables it. A module
# exclude cannot stop this, because no Python import is involved, so the spec filters the
# collected files by name.
QT_VIRTUAL_KEYBOARD_NAME = "virtualkeyboard"


def is_qt_virtual_keyboard_entry(entry: tuple[str, ...]) -> bool:
    """Return whether a PyInstaller ``(bundle_name, source, typecode)`` entry is the keyboard."""
    return QT_VIRTUAL_KEYBOARD_NAME in entry[0].lower()
