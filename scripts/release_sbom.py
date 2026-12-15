#!/usr/bin/env python3
"""Release SBOM/attribution evidence helpers for the frozen build.

Subcommands used by ``.github/workflows/build.yml`` after the frozen decoder
check:

* ``record-wheel`` — record the exact hash-locked wheel (python-gdcm) filename,
  SHA-256, version, and platform tags, verified against ``requirements.txt``.
* ``sanitize`` — strip SBOM tooling components (repairing the dependency
  graph), rewrite bundle/runner prefixes to placeholders, and reject
  host-specific absolute paths.
* ``grype-summary`` — turn a Grype JSON report into a plain Markdown summary
  (always succeeds; report-only evidence).
* ``verify-artifacts`` — apply the same path policy to every evidence file
  before upload.

Every emitted artifact is path-free: no runner/home/temp/toolcache paths and no
local DICOM data. Findings print only JSON pointers and categories, never the
matched value.

Requirements: Python 3.10+ standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from grype_triage import (
    classify_findings,
    render_markdown,
    render_summary,
    triage_to_dict,
)

# Host-specific paths (strict detector). Narrow excludes tmproot only.
_PATH_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("drive", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:(?:\\|/)[A-Za-z0-9._~$%]")),
    ("unc", re.compile(r"\\\\[A-Za-z0-9._-][^\\\s]*\\")),
    ("home", re.compile(r"(?<![\w.:/])/(?:Users|home)/[^/\s\"']+(?=[/\s\"']|$)")),
    ("toolcache", re.compile(r"(?<![\w.:/])/(?:opt/)?hostedtoolcache/")),
    ("temp", re.compile(r"(?<![\w.:/])/(?:private/var|var)/folders/")),
    ("tmproot", re.compile(r"(?<![\w.:/])(?:/tmp|/var/tmp)/")),
    ("runner", re.compile(r"(?<![\w.:/])/(?:runner|workspace|__w)/")),
    (
        "msys",
        re.compile(
            r"(?<![\w.:/])/[A-Za-z]/(?:a/|Users/|home/|hostedtoolcache/)", re.IGNORECASE
        ),
    ),
    ("file", re.compile(r"file://(?:/|[A-Za-z]:[\\/])")),
)
_NARROW_EXCLUDED = frozenset({"tmproot"})
_URL_TOKEN = re.compile(r"https?://\S+", re.IGNORECASE)


class EvidenceError(ValueError):
    """Raised for an invalid input or an unsafe artifact."""


def _normalize_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).strip().lower()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _wheel_sha256(requirements: Path, name: str) -> tuple[str, set[str]]:
    """Return the exact requirement stanza and its locked hex digests."""
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in requirements.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if current is not None and stripped.startswith("--hash="):
            current.append(stripped)
            continue
        if current is not None:
            blocks.append(current)
            current = None
        if not stripped or stripped.startswith("#"):
            continue
        requirement = stripped.split(";", 1)[0].strip()
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?\s*==\s*", requirement)
        if match and _normalize_name(match.group(1)) == _normalize_name(name):
            current = [stripped]
    if current is not None:
        blocks.append(current)
    if len(blocks) != 1:
        raise EvidenceError(
            f"expected exactly one {name} stanza in {requirements.name}, found {len(blocks)}"
        )
    stanza = blocks[0]
    hashes = {
        hashed
        for line in stanza
        for hashed in re.findall(r"--hash=sha256:([0-9a-f]{64})", line)
    }
    if not hashes:
        raise EvidenceError(f"{name} stanza has no --hash entries")
    return "\n".join(stanza) + "\n", hashes


def _wheel_metadata(wheel: Path) -> dict[str, str]:
    with zipfile.ZipFile(wheel) as archive:
        metadata_name = next(
            (
                name
                for name in archive.namelist()
                if name.endswith(".dist-info/METADATA")
            ),
            None,
        )
        if metadata_name is None:
            return {}
        text = archive.read(metadata_name).decode("utf-8", "replace")
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if not line:
            break
        key, _, value = line.partition(":")
        if key in {"Name", "Version", "Requires-Python"}:
            fields[key] = value.strip()
    return fields


def _parse_wheel_name(wheel: Path) -> dict[str, str]:
    parts = wheel.stem.split("-")
    if len(parts) not in {5, 6}:
        raise EvidenceError(f"unrecognised wheel filename shape: {wheel.name}")
    return {
        "filename": wheel.name,
        "distribution": parts[0],
        "version": parts[1],
        "python_tag": parts[-3],
        "abi_tag": parts[-2],
        "platform_tag": parts[-1],
    }


def record_wheel(args: argparse.Namespace) -> int:
    requirements = Path(args.requirements)
    stanza, locked = _wheel_sha256(requirements, args.name)
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise EvidenceError("wheel download directory must be empty")
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix=".txt", delete=False
    ) as handle:
        handle.write(stanza)
        temp_requirements = Path(handle.name)
    try:
        result = subprocess.run(
            [
                args.python,
                "-m",
                "pip",
                "download",
                "--require-hashes",
                "--no-deps",
                "--dest",
                str(dest),
                "-r",
                str(temp_requirements),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        temp_requirements.unlink(missing_ok=True)
    if result.returncode != 0:
        raise EvidenceError(
            f"pip download failed for {args.name} (exit {result.returncode})"
        )
    wheels = sorted(dest.glob("*.whl"))
    if len(wheels) != 1:
        raise EvidenceError(
            f"expected one wheel in the download dir, found {len(wheels)}"
        )
    wheel = wheels[0]
    digest = _sha256(wheel)
    if digest not in locked:
        raise EvidenceError("downloaded wheel hash is not among the locked hashes")
    record: dict[str, Any] = dict(_parse_wheel_name(wheel))
    record.update(
        {
            "schema": "release-wheel/v1",
            "sha256": digest,
            "runner_os": args.runner_os or os.environ.get("RUNNER_OS", ""),
            "runner_arch": args.runner_arch or os.environ.get("RUNNER_ARCH", ""),
            "lock_verified": True,
            "requirements": requirements.name,
        }
    )
    record.update(
        {
            key.lower().replace("-", "_"): value
            for key, value in _wheel_metadata(wheel).items()
        }
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print("[sbom] recorded the locked wheel")
    return 0


_SAFE_POINTER_KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _iter_strings(value: Any, pointer: str = "$"):
    if isinstance(value, str):
        yield pointer, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield f"{pointer}.<key>", str(key)
            # Echo only simple identifier keys so a path-like key never reaches a log.
            label = str(key) if _SAFE_POINTER_KEY.fullmatch(str(key)) else "<key>"
            yield from _iter_strings(child, f"{pointer}.{label}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _iter_strings(child, f"{pointer}[{index}]")


def _set_strings(value: Any, transform: Any) -> Any:
    if isinstance(value, str):
        return transform(value)
    if isinstance(value, dict):
        return {key: _set_strings(child, transform) for key, child in value.items()}
    if isinstance(value, list):
        return [_set_strings(child, transform) for child in value]
    return value


def _is_advisory_text(pointer: str) -> bool:
    """Upstream advisory prose (public CVE text), never runner evidence.

    Only vulnerability descriptions are exempt; descriptor/config fields and
    component properties/locations stay under the strict detector.
    """
    if pointer.endswith(".vulnerability.description"):
        return True
    return ".relatedVulnerabilities[" in pointer and pointer.endswith(".description")


def find_paths(value: Any, *, narrow: bool = False) -> list[tuple[str, str]]:
    """Return (JSON pointer, category) for host-specific path hits."""
    hits: list[tuple[str, str]] = []
    for pointer, text in _iter_strings(value):
        if _is_advisory_text(pointer):
            continue
        # Exempt only URL tokens; keep scanning any path after/before them.
        scrubbed = _URL_TOKEN.sub(" ", text)
        for category, pattern in _PATH_PATTERNS:
            if narrow and category in _NARROW_EXCLUDED:
                continue
            if pattern.search(scrubbed):
                hits.append((pointer, category))
                break
    return hits


def _bundle_prefixes(bundle: Path) -> list[str]:
    absolute = os.path.abspath(os.path.normpath(str(bundle)))
    prefixes = {
        absolute,
        absolute.replace(os.sep, "/"),
        absolute.replace("/", "\\"),
        os.path.normpath(str(bundle)),
        os.path.normpath(str(bundle)).replace(os.sep, "/"),
        f"file://{absolute.replace(os.sep, '/')}",
        f"file:///{absolute.replace(os.sep, '/').lstrip('/')}",
    }
    return sorted((prefix for prefix in prefixes if prefix), key=len, reverse=True)


def _relative_to_bundle(text: str, bundle: Path) -> str:
    for prefix in _bundle_prefixes(bundle):
        if prefix and prefix in text:
            remainder = text.replace(prefix, "", 1)
            remainder = remainder.replace("\\", "/").lstrip("/")
            return remainder or os.path.basename(str(bundle))
    return text


def _strip_components(bom: dict[str, Any], names: set[str]) -> list[str]:
    components = bom.get("components")
    if not isinstance(components, list):
        return []
    removed_refs: set[str] = set()
    kept: list[Any] = []
    for component in components:
        if (
            isinstance(component, dict)
            and _normalize_name(str(component.get("name", ""))) in names
        ):
            bom_ref = component.get("bom-ref")
            if isinstance(bom_ref, str):
                removed_refs.add(bom_ref)
            continue
        kept.append(component)
    bom["components"] = kept
    if not removed_refs:
        return []
    dependencies = bom.get("dependencies")
    if isinstance(dependencies, list):
        repaired: list[Any] = []
        for dependency in dependencies:
            if not isinstance(dependency, dict):
                repaired.append(dependency)
                continue
            if dependency.get("ref") in removed_refs:
                continue
            for field in ("dependsOn", "provides"):
                values = dependency.get(field)
                if isinstance(values, list):
                    dependency[field] = [v for v in values if v not in removed_refs]
            repaired.append(dependency)
        bom["dependencies"] = repaired
    _strip_refs_from_compositions(bom, removed_refs)
    return sorted(removed_refs)


def _strip_refs_from_compositions(bom: dict[str, Any], removed_refs: set[str]) -> None:
    compositions = bom.get("compositions")
    if not isinstance(compositions, list):
        return
    for composition in compositions:
        if not isinstance(composition, dict):
            continue
        for field in ("assemblies", "dependencies"):
            values = composition.get(field)
            if isinstance(values, list):
                composition[field] = [v for v in values if v not in removed_refs]


def _list_field_refs(mapping: dict[str, Any], fields: tuple[str, ...]) -> list[Any]:
    refs: list[Any] = []
    for field in fields:
        values = mapping.get(field)
        if isinstance(values, list):
            refs.extend(values)
    return refs


def _dependency_refs(bom: dict[str, Any]) -> list[Any]:
    refs: list[Any] = []
    for dependency in bom.get("dependencies", []) or []:
        if isinstance(dependency, dict):
            refs.append(dependency.get("ref"))
            refs.extend(_list_field_refs(dependency, ("dependsOn", "provides")))
    return refs


def _composition_refs(bom: dict[str, Any]) -> list[Any]:
    refs: list[Any] = []
    for composition in bom.get("compositions", []) or []:
        if isinstance(composition, dict):
            refs.extend(_list_field_refs(composition, ("assemblies", "dependencies")))
    return refs


def _vulnerability_refs(bom: dict[str, Any]) -> list[Any]:
    refs: list[Any] = []
    for vulnerability in bom.get("vulnerabilities", []) or []:
        if not isinstance(vulnerability, dict):
            continue
        for affect in vulnerability.get("affects", []) or []:
            if isinstance(affect, dict):
                refs.append(affect.get("ref"))
    return refs


def _annotation_refs(bom: dict[str, Any]) -> list[Any]:
    refs: list[Any] = []
    for annotation in bom.get("annotations", []) or []:
        if not isinstance(annotation, dict):
            continue
        for subject in annotation.get("subjects", []) or []:
            if isinstance(subject, dict):
                refs.append(subject.get("ref"))
    return refs


def _referenced_refs(bom: dict[str, Any]) -> list[Any]:
    return [
        *_dependency_refs(bom),
        *_composition_refs(bom),
        *_vulnerability_refs(bom),
        *_annotation_refs(bom),
    ]


def _assert_graph_closed(bom: dict[str, Any]) -> None:
    refs = {
        component.get("bom-ref")
        for component in bom.get("components", [])
        if isinstance(component, dict)
    }
    metadata = bom.get("metadata", {})
    if isinstance(metadata, dict):
        component = metadata.get("component")
        if isinstance(component, dict) and component.get("bom-ref"):
            refs.add(component["bom-ref"])
    for value in _referenced_refs(bom):
        if isinstance(value, str) and value not in refs:
            raise EvidenceError(f"SBOM dependency graph references missing {value}")


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{path.name} is not a readable JSON report") from exc


def _load_sanitize_input(source: Path, skip_missing: bool) -> tuple[Any, bool]:
    """Return (bom, skipped); a report-only miss is removed with a plain message."""
    if not source.is_file() or source.stat().st_size == 0:
        if skip_missing:
            source.unlink(missing_ok=True)
            print("[sbom] report missing or empty; skipping")
            return None, True
        raise EvidenceError(f"{source.name} is missing or empty")
    try:
        return _load_json(source), False
    except EvidenceError:
        if skip_missing:
            source.unlink(missing_ok=True)
            print("[sbom] report is not parsable; skipping")
            return None, True
        raise


def _strip_requested_components(bom: dict[str, Any], spec: str) -> None:
    names = {_normalize_name(name) for name in spec.split(",") if name.strip()}
    removed = _strip_components(bom, names)
    if removed:
        print(f"[sbom] stripped {len(removed)} SBOM tooling component(s)")
        _assert_graph_closed(bom)


def _rewrite_bundle_paths(bom: dict[str, Any], bundle: Path) -> None:
    bom.update(_set_strings(bom, lambda text: _relative_to_bundle(text, bundle)))
    metadata = bom.get("metadata")
    if not isinstance(metadata, dict):
        return
    component = metadata.get("component")
    if not isinstance(component, dict) or not isinstance(component.get("name"), str):
        return
    name = component["name"].replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:/", name):
        component["name"] = os.path.basename(str(bundle))


def _apply_rewrite_prefixes(bom: dict[str, Any], pairs: list[str]) -> None:
    parsed: list[tuple[str, str]] = []
    for pair in pairs:
        old, _, new = pair.partition("=")
        if not old:
            raise EvidenceError(f"invalid --rewrite-prefix value: {pair}")
        parsed.append((old, new))
    # Longest first: a parent prefix (RUNNER_TEMP) must not consume a child.
    for old, new in sorted(parsed, key=lambda item: len(item[0]), reverse=True):
        bom.update(
            _set_strings(bom, lambda text, old=old, new=new: text.replace(old, new))
        )


def _report_hits(bom: Any) -> int:
    hits = find_paths(bom)
    if not hits:
        return 0
    for pointer, category in hits[:20]:
        print(f"[sbom] unsafe path ({category}) at {pointer}")
    print(f"[sbom] {len(hits)} unsafe path occurrence(s) remain")
    return 1


def sanitize(args: argparse.Namespace) -> int:
    source = Path(args.input)
    bom, skipped = _load_sanitize_input(source, args.skip_missing)
    if skipped:
        return 0
    if args.strip_components:
        _strip_requested_components(bom, args.strip_components)
    if args.bundle:
        _rewrite_bundle_paths(bom, Path(args.bundle))
    if args.rewrite_prefix:
        _apply_rewrite_prefixes(bom, args.rewrite_prefix)
    out = Path(args.output) if args.output else source
    out.parent.mkdir(parents=True, exist_ok=True)
    if _report_hits(bom):
        out.unlink(missing_ok=True)
        print("[sbom] unsafe report not written")
        return 1
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{out.name}.", suffix=".tmp", dir=out.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(bom, indent=2) + "\n")
        os.replace(temp_name, out)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise
    print("[sbom] sanitized report")
    return 0


def _load_bundle(path: str) -> tuple[list[dict[str, Any]] | None, str]:
    """Return (components, syft_version); a missing/malformed SBOM is None."""
    if not path:
        return None, ""
    try:
        data = _load_json(Path(path))
    except EvidenceError:
        return None, ""
    if not isinstance(data, dict):
        return None, ""
    components = data.get("components")
    metadata = data.get("metadata")
    tools = metadata.get("tools") if isinstance(metadata, dict) else None
    tool_components = tools.get("components") if isinstance(tools, dict) else None
    syft = ""
    for component in tool_components if isinstance(tool_components, list) else []:
        if (
            isinstance(component, dict)
            and str(component.get("name", "")).lower() == "syft"
            and component.get("version")
        ):
            syft = str(component["version"])
            break
    return (components if isinstance(components, list) else None), syft


def _tool_versions(report: dict[str, Any], syft_version: str) -> dict[str, str]:
    versions: dict[str, str] = {}
    descriptor = report.get("descriptor")
    if isinstance(descriptor, dict):
        if descriptor.get("name") and descriptor.get("version"):
            versions[str(descriptor["name"]).lower()] = str(descriptor["version"])
        db = descriptor.get("db")
        status = db.get("status") if isinstance(db, dict) else None
        if isinstance(status, dict) and status.get("schemaVersion"):
            versions["grype_db_schema"] = str(status["schemaVersion"])
    if syft_version:
        versions["syft"] = syft_version
    return versions


def grype_summary(args: argparse.Namespace) -> int:
    source = Path(args.json)
    text = ""
    try:
        report = _load_json(source)
        if not isinstance(report, dict):
            raise EvidenceError("Grype report is not a JSON object")
    except EvidenceError:
        text = (
            "# Grype triage (report-only)\n\n"
            f"Grype did not produce a report (exit `{args.grype_exit}`).\n"
            "Report-only evidence; continue with the SBOMs and attribution.\n"
        )
    else:
        components, syft_version = _load_bundle(args.bundle_sbom)
        versions = _tool_versions(report, syft_version)
        matches = report.get("matches")
        triage = classify_findings(
            matches if isinstance(matches, list) else [],
            components,
            tool_versions=versions,
            platform=args.platform,
        )
        text = render_summary(triage, top=args.top)
        if args.classified_out:
            out = Path(args.classified_out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(
                json.dumps(triage_to_dict(triage), indent=2) + "\n",
                encoding="utf-8",
            )
        if args.classified_markdown:
            out = Path(args.classified_markdown)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(render_markdown(triage), encoding="utf-8")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    if args.step_summary:
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with Path(summary).open("a", encoding="utf-8") as handle:
                handle.write(text + "\n")
    print("[sbom] wrote the Grype triage summary")
    return 0


def _is_scanner_grype_report(name: str) -> bool:
    return name.startswith("grype-") and not name.startswith(
        ("grype-summary-", "grype-classified-")
    )


def _verify_file(path: Path) -> int:
    name = path.name
    if name.endswith(".md") and name.startswith(
        ("THIRD_PARTY_LICENSES-", "grype-summary-", "grype-classified-")
    ):
        return _verify_text(path, narrow=True)
    if not name.endswith(".json"):
        return 0
    try:
        data = _load_json(path)
    except EvidenceError:
        if _is_scanner_grype_report(name):
            try:
                path.unlink()
            except OSError:
                print("[sbom] Grype report is not parsable and could not be removed")
                return 1
            print("[sbom] Grype report is not parsable; removed (report-only)")
            return 0
        print("[sbom] JSON evidence artifact is not readable")
        return 1
    failures = 0
    if name.startswith("python-gdcm-wheel-"):
        if not (isinstance(data, dict) and data.get("lock_verified") is True):
            print("[sbom] wheel record is not lock-verified")
            failures += 1
    hits = find_paths(data)
    for pointer, category in hits[:20]:
        print(f"[sbom] unsafe path ({category}) at {pointer}")
    return failures + len(hits)


def verify_artifacts(args: argparse.Namespace) -> int:
    directory = Path(args.dir)
    if not directory.is_dir():
        raise EvidenceError(f"evidence directory not found: {directory.name}")
    failures = sum(
        _verify_file(path) for path in sorted(directory.iterdir()) if path.is_file()
    )
    if failures:
        print(f"[sbom] {failures} evidence problem(s)")
        return 1
    print("[sbom] release evidence is path-free")
    return 0


def _verify_text(path: Path, *, narrow: bool) -> int:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        print("[sbom] evidence document is unreadable")
        return 1
    hits = find_paths(text, narrow=narrow)
    for _, category in hits[:20]:
        print(f"[sbom] unsafe path ({category}) in evidence document")
    return len(hits)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    wheel = sub.add_parser("record-wheel", help="record a hash-locked wheel")
    wheel.add_argument("--requirements", required=True)
    wheel.add_argument("--name", required=True)
    wheel.add_argument("--dest", required=True)
    wheel.add_argument("--out", required=True)
    wheel.add_argument("--python", default=sys.executable)
    wheel.add_argument("--runner-os", default="")
    wheel.add_argument("--runner-arch", default="")
    wheel.set_defaults(func=record_wheel)

    clean = sub.add_parser(
        "sanitize", help="strip components and enforce path-free JSON"
    )
    clean.add_argument("--input", required=True)
    clean.add_argument("--output", default="")
    clean.add_argument("--bundle", default="")
    clean.add_argument("--strip-components", default="")
    clean.add_argument("--rewrite-prefix", action="append", default=[])
    clean.add_argument("--skip-missing", action="store_true")
    clean.set_defaults(func=sanitize)

    summary = sub.add_parser("grype-summary", help="write a plain Grype summary")
    summary.add_argument("--json", required=True)
    summary.add_argument("--out", required=True)
    summary.add_argument("--grype-exit", default="unknown")
    summary.add_argument("--top", type=int, default=10)
    summary.add_argument("--bundle-sbom", default="")
    summary.add_argument("--classified-out", default="")
    summary.add_argument("--classified-markdown", default="")
    summary.add_argument("--platform", default="")
    summary.add_argument("--step-summary", action="store_true")
    summary.set_defaults(func=grype_summary)

    verify = sub.add_parser("verify-artifacts", help="check every evidence file")
    verify.add_argument("--dir", required=True)
    verify.set_defaults(func=verify_artifacts)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.func(args)
    except EvidenceError:
        print("[sbom] release evidence check failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
