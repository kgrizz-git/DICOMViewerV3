"""
Pytest and unittest configuration for Radish DICOM Viewer tests.

Adds project src/ to sys.path so tests can import from core, utils, gui, tools, etc.
Run tests from project root with:
  - pytest
  - python -m unittest discover -s tests -p "test_*.py"
  - python tests/run_tests.py
"""

import os
import sys

import pytest

# Match the CI configuration and permit QWidget visibility tests on headless
# developer/agent hosts. Set this before any test module creates QApplication.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Add src to path so that "from core.xxx" and "from utils.xxx" work
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src_dir = os.path.join(_project_root, "src")
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)


# Holds the process-wide QApplication so it can never be garbage collected.
_QAPP = None


def pytest_configure(config):
    """Register markers and create the process-wide QApplication.

    The QApplication must exist before *any* test runs. A test that creates a
    bare ``QCoreApplication`` first would otherwise win the race and poison the
    process: ``QCoreApplication`` is non-GUI, so every later widget
    construction aborts with "QWidget: Cannot create a QWidget without
    QApplication". Serial ordering usually hides this; pytest-xdist shards
    tests across workers in a different order and exposes it.
    """
    config.addinivalue_line("markers", "qt: mark test as requiring QApplication (PySide6)")

    global _QAPP
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return  # PySide6 absent; qapp-dependent tests skip themselves.
    _QAPP = QApplication.instance()
    if _QAPP is None:
        _QAPP = QApplication(sys.argv[:1])


@pytest.fixture(scope="session")
def qapp():
    """Provide QApplication for tests that need Qt (e.g. measurement_items). One per test session."""
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        pytest.skip("PySide6 not installed")
    # Check the *type*, not merely existence: a stray QCoreApplication is
    # non-None but cannot host widgets, and must not satisfy this guard.
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        if app is not None:
            raise RuntimeError(
                f"A non-GUI {type(app).__name__} owns this process; widgets cannot be "
                "created. Depend on the qapp fixture instead of constructing a "
                "QCoreApplication in a test."
            )
        app = QApplication(sys.argv[:1])
    return app


# Set to "1" on hosts with no usable OpenGL 3.2 driver (GitHub's Windows runners).
NO_NATIVE_GL_ENV = "DICOMVIEWER_TEST_NO_NATIVE_GL"


@pytest.fixture(autouse=True)
def _skip_vtk_render_window_without_gl():
    """Skip a test when it would start a real VTK interactor on a GL-less host.

    There, ``vtkGenericRenderWindowInteractor.Initialize()`` is a fatal access
    violation that kills the pytest-xdist worker rather than failing one test.
    Every 3D surface goes through ``render_surface.create_interactor``, so one
    patch covers them all. A test that patches it itself still runs, because its
    own patch is applied after this autouse fixture's.

    Use a context-managed MonkeyPatch instead of requesting pytest's
    ``monkeypatch`` fixture: depending on that fixture would move its teardown
    after Qt widget fixtures, so a test restoring an attribute on a destroyed
    QMenu can crash.
    """
    if os.environ.get(NO_NATIVE_GL_ENV) != "1":
        yield
        return
    try:
        from gui.volume import render_surface
    except ImportError:
        yield
        return

    def _skip(_render_window):
        pytest.skip(f"needs native OpenGL; {NO_NATIVE_GL_ENV}=1 on this host")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(render_surface, "create_interactor", _skip)
        yield


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session):
    """Delete remaining test widgets before PySide's interpreter cleanup.

    xdist reports worker completion before Python finalization, so a native
    crash in PySide's atexit handler can accompany an otherwise green suite.
    Keep QApplication alive and deliver DeferredDelete while Python callbacks
    and their modules are still available. Per-test widget scopes remain
    necessary to prevent stale windows affecting later tests.
    """
    if _QAPP is None:
        return
    from qt_widget_scope import destroy_widgets, top_level_widgets

    destroy_widgets(top_level_widgets())
    # Closing widgets can create auxiliary windows through their callbacks.
    destroy_widgets(top_level_widgets())
