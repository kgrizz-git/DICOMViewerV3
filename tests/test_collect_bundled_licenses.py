"""Tests for the build step that gathers a license text for every packaged component."""

from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import collect_bundled_licenses as licenses
from collect_bundled_licenses import LicenseCollectionError, SystemPackage
from spec_build_support import LICENSE_INDEX, run_spec

_PREFIX = "resources/licenses/third_party"


class _Build:
    """A small stand-in for an environment that PyInstaller packages."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.repo = root / "repo"
        self.site = root / "python" / "lib" / "site-packages"
        self.python = root / "python"
        self.common = root / "common-licenses"
        self.system: dict[str, SystemPackage] = {}
        self.pins = ["numpy==2.0"]
        self.write(self.repo / _PREFIX / "python.txt")
        for name in (
            "openssl",
            "tcl-tk",
            "pyinstaller",
            "pyinstaller-hooks-contrib",
            "icons",
            "microsoft-runtime",
        ):
            self.write(self.repo / _PREFIX / f"{name}.txt")

    @staticmethod
    def write(path: Path, text: str = "text") -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def package(self, name: str, *files: str, version: str = "2.0") -> str:
        """Install a fake package and return the path of its module."""
        info = f"{name}-{version}.dist-info"
        self.write(self.site / info / "METADATA", f"Name: {name}\nVersion: {version}\n")
        module = f"{name}/__init__.py"
        for file in (module, *files):
            self.write(self.site / file)
        record = "".join(f"{file},,\n" for file in (module, *files, f"{info}/METADATA"))
        self.write(self.site / info / "RECORD", record)
        return str(self.site / module)

    def system_library(self, name: str, copyright_text: str) -> str:
        library = self.write(self.root / "usr" / f"{name}.so.1")
        notice = self.write(self.root / "doc" / name / "copyright", copyright_text)
        self.system[str(library)] = SystemPackage(name, "1.0-1", notice)
        return str(library)

    def collect(self, *sources: str, kind: str = "BINARY") -> dict[str, str]:
        """Collect for the given files and return ``{name in the app: source}``."""
        self.write(self.repo / "requirements.txt", "\n".join(self.pins) + "\n")
        entries = licenses.collect_license_entries(
            [(Path(source).name, source, kind) for source in sources],
            repo_root=self.repo,
            work_dir=self.root / "work",
            distributions=list(metadata.distributions(path=[str(self.site)])),
            python_roots=[str(self.python)],
            system_packages=lambda paths: {
                path: self.system[path] for path in paths if path in self.system
            },
            common_licenses=self.common,
        )
        assert {entry[2] for entry in entries} == {"DATA"}
        assert len({entry[0] for entry in entries}) == len(entries)
        return {name: source for name, source, _kind in entries}

    def problems(self, *sources: str) -> str:
        with pytest.raises(LicenseCollectionError) as failure:
            self.collect(*sources)
        message = str(failure.value)
        assert str(self.root) not in message, "messages must not show host paths"
        return message


@pytest.fixture
def build(tmp_path: Path) -> _Build:
    return _Build(tmp_path)


def _index(collected: dict[str, str]) -> str:
    return Path(collected[f"{_PREFIX}/INDEX.txt"]).read_text(encoding="utf-8")


def test_package_texts_are_collected_and_listed(build: _Build) -> None:
    module = build.package(
        "numpy",
        "numpy-2.0.dist-info/licenses/LICENSE.txt",
        "numpy-2.0.dist-info/licenses/random/LICENSE.md",
        "numpy/license.py",
    )
    collected = build.collect(module)
    assert f"{_PREFIX}/python/numpy-2.0/LICENSE.txt" in collected
    assert f"{_PREFIX}/python/numpy-2.0/random/LICENSE.md" in collected
    assert not any(name.endswith("license.py") for name in collected)
    index = _index(collected)
    assert "numpy 2.0\n    python/numpy-2.0/LICENSE.txt\n" in index
    assert "PyInstaller bootloader\n    pyinstaller.txt\n" in index
    assert "Icons\n    icons.txt\n" in index


def test_declared_license_files_are_collected_under_any_name(build: _Build) -> None:
    folder = "numpy-2.0.dist-info/licenses"
    module = build.package(
        "numpy",
        f"{folder}/src/dragon4_LICENSE.txt",
        f"{folder}/LicenseRef-Qt-Commercial.txt",
        "numpy/tests/dragon4_LICENSE.txt",
    )
    texts = {name for name in build.collect(module) if "/python/" in name}
    assert texts == {f"{_PREFIX}/python/numpy-2.0/src/dragon4_LICENSE.txt"}


def test_package_without_any_text_stops_the_build(build: _Build) -> None:
    assert "numpy: no license text" in build.problems(build.package("numpy"))


def test_tracked_text_covers_a_package_that_ships_none(build: _Build) -> None:
    build.pins.append("quaac==1.0")
    module = build.package("quaac", version="1.0")
    assert "quaac: argue-quaac.txt is missing" in build.problems(module)
    build.write(build.repo / _PREFIX / "argue-quaac.txt")
    assert "quaac 1.0\n    argue-quaac.txt\n" in _index(build.collect(module))


def test_package_that_only_the_build_has_stops_the_build(build: _Build) -> None:
    module = build.package("lxml", "lxml-2.0.dist-info/LICENSE")
    assert "lxml: packaged but not in requirements.txt" in build.problems(module)


def test_every_problem_is_reported_at_once(build: _Build) -> None:
    stray = build.write(build.root / "usr" / "libstray.so.2")
    message = build.problems(build.package("numpy"), build.package("lxml"), str(stray))
    for part in (
        "numpy:",
        "lxml:",
        "libstray.so.2: can't tell where this file is from",
    ):
        assert part in message


def test_file_in_site_packages_without_a_package_is_not_credited_to_python(
    build: _Build,
) -> None:
    stray = build.write(build.site / "copied_in.py")
    assert "copied_in.py: can't tell" in build.problems(str(stray))


def test_file_without_a_package_in_the_repository_venv_stops_the_build(
    build: _Build,
) -> None:
    site = build.repo / ".venv" / "lib" / "site-packages"
    stray = build.write(site / "copied_in.py")
    assert "copied_in.py: can't tell" in build.problems(str(stray))


def test_package_in_the_repository_venv_is_credited_and_pin_checked(
    build: _Build,
) -> None:
    build.site = build.repo / ".venv" / "lib" / "site-packages"
    module = build.package(
        "numpy", "numpy-2.0.dist-info/licenses/LICENSE.txt"
    )
    collected = build.collect(module)
    assert f"{_PREFIX}/python/numpy-2.0/LICENSE.txt" in collected
    assert "numpy 2.0\n    python/numpy-2.0/LICENSE.txt\n" in _index(collected)
    unpinned = build.package("lxml", "lxml-2.0.dist-info/LICENSE")
    assert "lxml: packaged but not in requirements.txt" in build.problems(unpinned)


def test_python_own_files_and_openssl(build: _Build) -> None:
    index = _index(build.collect(str(build.write(build.python / "lib" / "json.py"))))
    assert "    python.txt\n    openssl.txt\n    tcl-tk.txt\n" in index


def test_system_python_does_not_claim_other_system_libraries(
    build: _Build, monkeypatch: pytest.MonkeyPatch
) -> None:
    build.python = build.root / "usr"
    monkeypatch.setattr(licenses, "_SHARED_PREFIXES", {licenses._key(build.python)})
    library = build.system_library("libglib", "notice")
    module = build.write(build.python / "lib" / "python3.12" / "json.py")
    index = _index(build.collect(library, str(module)))
    assert "libglib (Ubuntu) 1.0-1\n" in index
    assert "\nPython " in index


def test_system_library_brings_the_licenses_its_notice_refers_to(build: _Build) -> None:
    for name in ("LGPL-2.1", "GPL-2", "Unused-1"):
        build.write(build.common / name)
    notice = "See /usr/share/common-licenses/LGPL-2.1, or `/usr/share/common-licenses/GPL-2'."
    first = build.system_library("libglib", notice)
    second = build.system_library("libcairo", notice)
    collected = build.collect(first, second)
    assert f"{_PREFIX}/linux/libglib.txt" in collected
    assert f"{_PREFIX}/linux/common-licenses/LGPL-2.1.txt" in collected
    assert f"{_PREFIX}/linux/common-licenses/GPL-2.txt" in collected
    assert not any("Unused" in name for name in collected)
    assert "libglib (Ubuntu) 1.0-1\n    linux/libglib.txt\n" in _index(collected)


def test_missing_license_that_a_notice_refers_to_stops_the_build(build: _Build) -> None:
    build.write(build.common / "GPL-2")
    notice = "/usr/share/common-licenses/GPL-2 and /usr/share/common-licenses/LGPL-2.1."
    message = build.problems(build.system_library("libglib", notice))
    assert "libglib: its notice refers to LGPL-2.1, which is not installed" in message
    assert "refers to GPL-2" not in message


def test_system_library_without_its_notice_stops_the_build(build: _Build) -> None:
    library = build.system_library("libglib", "notice")
    build.system[library].copyright_file.unlink()
    assert "libglib: its copyright file is not installed" in build.problems(library)


@pytest.mark.parametrize(
    ("file_name", "component"),
    [
        ("VCRUNTIME140_1.dll", "Microsoft C and C++ runtime"),
        ("MSVCP140.dll", "Microsoft C and C++ runtime"),
        ("ucrtbase.dll", "Microsoft C and C++ runtime"),
        ("api-ms-win-crt-math-l1-1-0.dll", "Microsoft C and C++ runtime"),
        ("libcrypto-3-x64.dll", "OpenSSL"),
        ("libssl.3.dylib", "OpenSSL"),
    ],
)
def test_runtime_libraries_are_known_by_name(
    build: _Build, file_name: str, component: str
) -> None:
    library = build.write(build.root / "elsewhere" / file_name)
    assert f"\n{component}\n" in _index(build.collect(str(library)))


def test_repository_files_links_and_stand_ins_need_no_text(build: _Build) -> None:
    app_file = str(build.write(build.repo / "src" / "main.py"))
    build.collect(app_file, "-", "", "libQt6Core.so")
    build.collect(str(build.root / "libtarget.so"), kind="SYMLINK")


def test_build_tool_files_are_not_app_components(build: _Build) -> None:
    module = build.package("pyinstaller")
    index = _index(build.collect(module))
    assert "pyinstaller 2.0" not in index
    assert "PyInstaller Community Hooks\n    pyinstaller-hooks-contrib.txt\n" in index


@pytest.mark.skipif(sys.platform != "linux", reason="dpkg is Linux only")
def test_missing_dpkg_leaves_libraries_unidentified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert licenses.find_system_packages(["/usr/lib/libexample.so"]) == {}


def test_repository_has_every_text_that_the_script_names() -> None:
    folder = _ROOT / licenses.BUNDLE_DIR
    named = {name for texts in licenses.PACKAGE_TEXTS.values() for name in texts}
    named |= set(licenses.PYTHON_TEXTS)
    named |= {text for _name, text in licenses.ALWAYS_LISTED}
    named |= {text for _pattern, _name, text in licenses._NATIVE_FILE_TEXTS}
    assert named == {path.name for path in folder.glob("*.txt")}
    for name in named:
        assert len((folder / name).read_text(encoding="utf-8")) > 300, name


def test_repository_texts_belong_to_pinned_packages() -> None:
    pinned = licenses.pinned_packages(_ROOT / "requirements.txt")
    assert set(licenses.PACKAGE_TEXTS) <= pinned


def test_openssl_text_has_the_credit_lines_its_old_license_asks_for() -> None:
    text = (_ROOT / licenses.BUNDLE_DIR / "openssl.txt").read_text(encoding="utf-8")
    flat = " ".join(text.replace("*", " ").split())
    assert "This product includes software developed by the OpenSSL Project" in flat
    assert "This product includes cryptographic software written by Eric Young" in flat
    assert "Copyright (c) 1998-2019 The OpenSSL Project. All rights reserved." in flat


def test_spec_and_workflow_run_the_license_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    library = ("libexample.so", "library", "BINARY")
    data = ("example.json", "data", "DATA")
    run = run_spec(monkeypatch, binaries=[library], datas=[data])
    assert run.license_input == [("main", "src/main.py", "PYMODULE"), library, data]
    assert LICENSE_INDEX in run.packaged_names()
    workflow = yaml.safe_load(
        (_ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    )
    steps = [step.get("name") for step in workflow["jobs"]["build"]["steps"]]
    check = steps.index("Verify third-party license texts are bundled")
    assert steps.index("Build executable") < check
    assert check < steps.index("Notarize and staple app (macOS)")
