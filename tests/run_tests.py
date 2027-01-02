"""
Test runner script for Radish DICOM Viewer.

Ensures src is on PYTHONPATH and runs pytest (or unittest if pytest not installed).
Run from project root:
  python tests/run_tests.py
  python tests/run_tests.py --unittest   # force unittest instead of pytest
Activate the project venv first, then from project root:
  .venv\\Scripts\\activate   (Windows cmd)
  .\\.venv\\Scripts\\Activate.ps1   (Windows PowerShell)
  source .venv/bin/activate   (Linux/macOS)
  python tests/run_tests.py
"""

import os
import subprocess
import sys


def main():
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src_dir = os.path.join(project_root, "src")
    os.path.join(project_root, "tests")

    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    os.chdir(project_root)
    env = os.environ.copy()
    env["PYTHONPATH"] = src_dir + os.pathsep + env.get("PYTHONPATH", "")

    use_unittest = "--unittest" in sys.argv
    if use_unittest:
        sys.argv.remove("--unittest")

    if use_unittest:
        return subprocess.call(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
            env=env,
            cwd=project_root,
        )
    try:
        import pytest  # noqa: F401 - availability probe

        # pytest.ini sets "-n auto", which only parses when pytest-xdist is
        # installed. Without it pytest exits on "unrecognized arguments: -n"
        # instead of running, so neutralise the ini addopts for this run.
        serial_override: list[str] = []
        try:
            import xdist  # noqa: F401 - availability probe
        except ImportError:
            print("pytest-xdist not installed; running serially.")
            print("For the parallel suite: pip install -r requirements-dev.txt")
            serial_override = ["-o", "addopts="]

        return subprocess.call(  # NOSONAR - list-form subprocess.call with no shell=True; sys.argv is forwarded as discrete argv entries, not interpolated into a shell string
            [sys.executable, "-m", "pytest", *serial_override, "tests", "-v", "--tb=short"]
            + [a for a in sys.argv[1:] if a != "--unittest"],
            env=env,
            cwd=project_root,
        )
    except ImportError:
        print("pytest not installed; falling back to unittest. Install with: pip install pytest")
        print(f"(Python used: {sys.executable})")
        return subprocess.call(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
            env=env,
            cwd=project_root,
        )

if __name__ == "__main__":
    sys.exit(main())
