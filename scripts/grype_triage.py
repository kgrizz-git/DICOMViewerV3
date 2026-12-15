"""Classify Grype findings by origin for release triage (report-only).

Inputs:
    - Grype JSON ``matches`` (artifact + vulnerability + fix metadata).
    - Optional Syft CycloneDX bundle components (for wheel ownership).

Outputs:
    - ``TriageReport`` (unique findings merged from duplicate matches).
    - Concise step-summary Markdown and a full classified Markdown table.

No Qt, no file IO: the CLI in ``release_sbom.py`` reads/writes files. Every path
emitted is bundle-relative; host paths never appear.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from typing import Any

SEVERITIES = ("Critical", "High", "Medium", "Low", "Negligible", "Unknown")
_SEVERITY_RANK = {name.lower(): index for index, name in enumerate(SEVERITIES)}
ORIGINS = ("distro", "python", "wheel-native", "other")
_ORIGIN_RANK = {name: index for index, name in enumerate(ORIGINS)}
_DETAILS = ("bundled-tool", "runtime", "unknown")
_DETAIL_RANK = {name: index for index, name in enumerate(_DETAILS)}
_FIX_RANK = {"not-fixed": 0, "wont-fix": 1, "unknown": 2}

# Distribution -> bundle path segments. Matched as path segments (never as a
# whole-string prefix), so "_internal/PySide6/..." and
# "Contents/Frameworks/PySide6/..." both match "PySide6".
WHEEL_DIRECTORIES: dict[str, tuple[str, ...]] = {
    "pyside6": ("PySide6", "shiboken6"),
    "pyside2": ("PySide2", "shiboken2"),
    "vtk": ("vtkmodules",),
    "python-gdcm": ("_gdcm", "gdcm"),
    "pillow": ("PIL", "Pillow.libs"),
    "numpy": ("numpy", "numpy.libs"),
    "scipy": ("scipy", "scipy.libs"),
    "matplotlib": ("matplotlib", "matplotlib.libs"),
    "cryptography": ("cryptography",),
    "pydantic-core": ("pydantic_core",),
    "lxml": ("lxml",),
    "opencv-python": ("cv2",),
    "scikit-learn": ("sklearn", "sklearn.libs"),
}
# Lowercased fnmatch patterns applied to the basename only.
WHEEL_BASENAMES = (
    "libgdcm*",
    "gdcm*.dll",
    "qt[56]*",
    "libqt[56]*",
    "libjpeg*",
    "libtiff*",
    "libwebp*",
    "libopenblas*",
    "libgfortran*",
    "libicu*",
    "libpng*",
    "libsharpyuv*",
    "libvtk*",
)
_RUNTIME_NAMES = frozenset({"python", "python3", "sqlite3", "zlib"})


def canonical_name(name: str) -> str:
    """Lowercase, with runs of ``-_.`` collapsed to ``-`` (PEP 503 style)."""
    return re.sub(r"[-_.]+", "-", str(name)).strip().lower()


def normalize_location(path: str) -> str:
    """Bundle-relative, ``/``-separated, no leading/trailing separator."""
    return str(path or "").replace("\\", "/").strip("/")


def _matches_directory(location: str, segment: str) -> bool:
    wanted = segment.strip("/")
    return f"/{wanted}/" in f"/{normalize_location(location)}/"


def build_presence(components: list[dict[str, Any]] | None) -> set[str]:
    """Canonical names of distributions/files present in the bundle SBOM."""
    present: set[str] = set()
    for component in components or []:
        if not isinstance(component, dict):
            continue
        name = component.get("name")
        if isinstance(name, str) and name:
            present.add(canonical_name(name))
        purl = component.get("purl")
        if isinstance(purl, str) and purl.startswith("pkg:pypi/"):
            package = purl[len("pkg:pypi/") :].split("@", 1)[0].split("/")[-1]
            if package:
                present.add(canonical_name(package))
    return present


def owner_present(distribution: str, present: set[str]) -> bool:
    """Exact distribution name, or a `<dist>-suffix` component (pyside6.abi3)."""
    canonical = canonical_name(distribution)
    return any(
        candidate == canonical or candidate.startswith(canonical + "-")
        for candidate in present
    )


def _artifact_locations(artifact: dict[str, Any]) -> list[str]:
    locations: list[str] = []
    for entry in artifact.get("locations") or []:
        if isinstance(entry, dict):
            location = entry.get("path")
            if isinstance(location, str) and location:
                locations.append(normalize_location(location))
    return locations


def _wheel_owner(locations: list[str], present: set[str]) -> str | None:
    matches: list[tuple[str, str]] = []
    for location in locations:
        for distribution, segments in WHEEL_DIRECTORIES.items():
            for segment in segments:
                if _matches_directory(location, segment):
                    matches.append((distribution, segment))
    if matches:
        # Longest segment wins; tie by distribution name for determinism.
        distribution, _ = min(matches, key=lambda item: (-len(item[1]), item[0]))
        return distribution if owner_present(distribution, present) else None
    for location in locations:
        basename = location.rsplit("/", 1)[-1].lower()
        if any(fnmatch.fnmatchcase(basename, pattern) for pattern in WHEEL_BASENAMES):
            return None
    return None


def _has_wheel_native(locations: list[str]) -> bool:
    for location in locations:
        if any(
            _matches_directory(location, segment)
            for segments in WHEEL_DIRECTORIES.values()
            for segment in segments
        ):
            return True
        basename = location.rsplit("/", 1)[-1].lower()
        if any(fnmatch.fnmatchcase(basename, pattern) for pattern in WHEEL_BASENAMES):
            return True
    return False


def _is_distro(kind: str, purl: str) -> bool:
    return kind in {"deb", "rpm", "apk", "alpm"} or purl.startswith(
        ("pkg:deb/", "pkg:rpm/", "pkg:apk/", "pkg:alpm/")
    )


def _is_python(kind: str, purl: str, language: str) -> bool:
    return (
        purl.startswith("pkg:pypi/")
        or kind in {"python", "python-package"}
        or language == "python"
    )


def _classify_other(name: str, locations: list[str]) -> tuple[str, str, str | None]:
    if name.lower() == "ffmpeg" or any(
        _matches_directory(location, "ffmpeg") for location in locations
    ):
        return "other", "bundled-tool", None
    if name.lower() in _RUNTIME_NAMES or any(
        _is_runtime_location(location) for location in locations
    ):
        return "other", "runtime", None
    return "other", "unknown", None


def classify_artifact(
    artifact: dict[str, Any], present: set[str]
) -> tuple[str, str, str | None]:
    """Return ``(origin, detail, owner)`` for one Grype artifact."""
    kind = str(artifact.get("type") or "").lower()
    purl = str(artifact.get("purl") or "")
    language = str(artifact.get("language") or "").lower()
    name = str(artifact.get("name") or "")
    if _is_distro(kind, purl):
        return "distro", "", None
    if _is_python(kind, purl, language):
        return "python", "", None
    locations = _artifact_locations(artifact)
    if _has_wheel_native(locations):
        return "wheel-native", "", _wheel_owner(locations, present)
    return _classify_other(name, locations)


def _is_runtime_location(location: str) -> bool:
    normalized = normalize_location(location)
    basename = normalized.rsplit("/", 1)[-1].lower()
    if normalized.startswith(("_internal/python", "_internal/libpython")):
        return True
    if basename.startswith("libpython"):
        return True
    return any(
        fnmatch.fnmatchcase(basename, pattern)
        for pattern in ("python3*.dll", "sqlite3*.dll", "zlib*.dll")
    )


def _severity(value: Any) -> str:
    name = str(value or "Unknown").lower()
    for severity in SEVERITIES:
        if severity.lower() == name:
            return severity
    return "Unknown"


def _rank(value: str, table: dict[str, int], default: int) -> int:
    return table.get(value, default)


@dataclass
class Finding:
    id: str
    ids: tuple[str, ...]
    package: str
    version: str
    origin: str
    detail: str
    owner: str | None
    severity: str
    fix_state: str
    fix_versions: tuple[str, ...]
    locations: tuple[str, ...]
    match_count: int


@dataclass
class TriageReport:
    platform: str
    tool_versions: dict[str, str]
    matches_total: int
    findings: list[Finding]
    owner_map_available: bool

    def _counts(self, findings: list[Finding]) -> dict[str, int]:
        counts: dict[str, int] = dict.fromkeys(SEVERITIES, 0)
        for finding in findings:
            counts[finding.severity] += 1
        return counts

    def _origin_row(self, origin: str, group: list[Finding]) -> dict[str, Any]:
        counts = self._counts(group)
        return {
            "origin": origin,
            "findings": len(group),
            "matches": sum(finding.match_count for finding in group),
            "severity": counts,
            "fixable_critical_high": sum(
                1
                for finding in group
                if finding.severity in {"Critical", "High"}
                and finding.fix_state == "fixed"
            ),
            "details": sorted({finding.detail for finding in group if finding.detail}),
            "detail_counts": {
                detail: sum(1 for finding in group if finding.detail == detail)
                for detail in _DETAILS
                if any(finding.detail == detail for finding in group)
            },
        }

    def origin_rollup(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for origin in ORIGINS:
            group = [finding for finding in self.findings if finding.origin == origin]
            if group:
                rows.append(self._origin_row(origin, group))
        return rows

    def totals(self) -> dict[str, Any]:
        counts = self._counts(self.findings)
        return {
            "matches": self.matches_total,
            "findings": len(self.findings),
            "severity": counts,
            "critical_high": counts["Critical"] + counts["High"],
            "fixable_critical_high": sum(
                1
                for finding in self.findings
                if finding.severity in {"Critical", "High"}
                and finding.fix_state == "fixed"
            ),
        }

    def top_critical_high(self, limit: int = 10) -> list[Finding]:
        selected = [
            finding
            for finding in self.findings
            if finding.severity in {"Critical", "High"}
        ]
        selected.sort(
            key=lambda finding: (
                _SEVERITY_RANK[finding.severity.lower()],
                _ORIGIN_RANK[finding.origin],
                finding.package,
                finding.version,
                finding.id,
            )
        )
        return selected[:limit]


def _merge_fix_state(current: str, observed: str) -> str:
    if observed == "fixed" or current == "fixed":
        return "fixed"
    if current == "":
        return observed
    if observed == "":
        return current
    return (
        current if _FIX_RANK.get(current, 9) <= _FIX_RANK.get(observed, 9) else observed
    )


def _match_ids(match: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    vulnerability = match.get("vulnerability") or {}
    primary = vulnerability.get("id")
    if isinstance(primary, str) and primary:
        ids.add(primary)
    for related in match.get("relatedVulnerabilities") or []:
        if isinstance(related, dict) and isinstance(related.get("id"), str):
            ids.add(related["id"])
    return ids


def _fix_versions(fix: dict[str, Any]) -> tuple[str, ...]:
    available = tuple(
        str(item.get("version"))
        for item in fix.get("available") or []
        if isinstance(item, dict) and item.get("version")
    )
    if available:
        return available
    return tuple(str(item) for item in fix.get("versions") or [] if item)


def _candidate(
    match: dict[str, Any], present: set[str]
) -> tuple[tuple[str, str, str], dict[str, Any]] | None:
    vulnerability = match.get("vulnerability") or {}
    artifact = match.get("artifact") or {}
    finding_id = vulnerability.get("id")
    name = artifact.get("name")
    if not isinstance(finding_id, str) or not isinstance(name, str):
        return None
    version = str(artifact.get("version") or "")
    fix = vulnerability.get("fix") or {}
    versions = _fix_versions(fix)
    origin, detail, owner = classify_artifact(artifact, present)
    return (finding_id, name, version), {
        "ids": _match_ids(match),
        "severity": _severity(vulnerability.get("severity")),
        "fix_state": str(fix.get("state") or "").strip().lower() or "unknown",
        "fix_versions": set(versions),
        "locations": set(_artifact_locations(artifact)),
        "match_count": 1,
        "origin": (origin, detail, owner),
    }


def _origin_rank(origin: str, detail: str) -> tuple[int, int, str, str]:
    return (
        _ORIGIN_RANK[origin],
        _DETAIL_RANK.get(detail, 0) if origin == "other" else 0,
        origin,
        detail,
    )


def _merge_match(entry: dict[str, Any], candidate: dict[str, Any]) -> None:
    entry["ids"] |= candidate["ids"]
    if (
        _SEVERITY_RANK[candidate["severity"].lower()]
        < _SEVERITY_RANK[entry["severity"].lower()]
    ):
        entry["severity"] = candidate["severity"]
    entry["fix_state"] = _merge_fix_state(entry["fix_state"], candidate["fix_state"])
    entry["fix_versions"].update(candidate["fix_versions"])
    entry["locations"].update(candidate["locations"])
    entry["match_count"] += candidate["match_count"]
    current = entry["origin"]
    if _origin_rank(*candidate["origin"][:2]) < _origin_rank(*current[:2]):
        entry["origin"] = candidate["origin"]


def _build_findings(
    merged: dict[tuple[str, str, str], dict[str, Any]],
) -> list[Finding]:
    findings: list[Finding] = []
    for (finding_id, name, version), entry in merged.items():
        origin, detail, owner = entry["origin"]
        findings.append(
            Finding(
                id=finding_id,
                ids=tuple(sorted(entry["ids"])),
                package=name,
                version=version,
                origin=origin,
                detail=detail,
                owner=owner,
                severity=entry["severity"],
                fix_state=entry["fix_state"],
                fix_versions=tuple(sorted(entry["fix_versions"])),
                locations=tuple(sorted(entry["locations"])),
                match_count=entry["match_count"],
            )
        )
    findings.sort(
        key=lambda finding: (
            _SEVERITY_RANK[finding.severity.lower()],
            _ORIGIN_RANK[finding.origin],
            finding.package,
            finding.version,
            finding.id,
        )
    )
    return findings


def classify_findings(
    matches: list[dict[str, Any]],
    bundle_components: list[dict[str, Any]] | None = None,
    *,
    tool_versions: dict[str, str] | None = None,
    platform: str = "",
) -> TriageReport:
    """Merge duplicate matches and classify each unique finding."""
    present = build_presence(bundle_components)
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for match in matches:
        if not isinstance(match, dict):
            continue
        candidate = _candidate(match, present)
        if candidate is None:
            continue
        key, data = candidate
        if key in merged:
            _merge_match(merged[key], data)
        else:
            merged[key] = data
    findings = _build_findings(merged)
    return TriageReport(
        platform=platform,
        tool_versions=dict(tool_versions or {}),
        matches_total=sum(finding.match_count for finding in findings),
        findings=findings,
        owner_map_available=bundle_components is not None,
    )


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _unowned_count(report: TriageReport) -> int:
    return sum(
        1
        for finding in report.findings
        if finding.origin == "wheel-native" and finding.owner is None
    )


def _unowned_lines(report: TriageReport) -> list[str]:
    """Distinguish a confirmed missing owner from an unavailable owner map."""
    unowned = _unowned_count(report)
    if not unowned:
        return []
    if report.owner_map_available:
        return [f"- Wheel-native findings without an owner component: {unowned}"]
    return [f"- Wheel-native findings with unknown ownership: {unowned}"]


def _summary_table(report: TriageReport) -> list[str]:
    lines = [
        "| Origin | Findings | Critical | High | Medium | Low | Negligible | Unknown | Fixable C/H |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in report.origin_rollup():
        severity = row["severity"]
        label = row["origin"]
        if row["detail_counts"]:
            label += (
                " ("
                + ", ".join(
                    f"{detail} {count}"
                    for detail, count in row["detail_counts"].items()
                )
                + ")"
            )
        lines.append(
            f"| {label} | {row['findings']} | {severity['Critical']} | "
            f"{severity['High']} | {severity['Medium']} | {severity['Low']} | "
            f"{severity['Negligible']} | {severity['Unknown']} | "
            f"{row['fixable_critical_high']} |"
        )
    return lines


def _top_lines(report: TriageReport, top: int) -> list[str]:
    lines: list[str] = []
    for finding in report.top_critical_high(top):
        label = finding.origin + (f"/{finding.detail}" if finding.detail else "")
        fix = (
            f"fix available ({', '.join(finding.fix_versions)})"
            if finding.fix_state == "fixed" and finding.fix_versions
            else f"fix: {finding.fix_state or 'unknown'}"
        )
        lines.append(
            f"- `{_cell(finding.package)}@{_cell(finding.version)}` — "
            f"{_cell(finding.id)} — {label} — {fix}"
        )
    return lines or ["- none"]


def render_summary(report: TriageReport, *, top: int = 10) -> str:
    totals = report.totals()
    versions = ", ".join(
        f"{name} {version}" for name, version in sorted(report.tool_versions.items())
    )
    lines = [
        "# Grype triage (report-only)",
        "",
        f"- Unique findings: **{totals['findings']}** ({totals['matches']} matches); "
        f"Critical/High: **{totals['critical_high']}** "
        f"({totals['fixable_critical_high']} fixable)",
    ]
    if versions:
        lines.append(f"- Tools: {versions}")
    if not report.owner_map_available:
        lines.append(
            "- Wheel owner map: unavailable (bundle SBOM missing or malformed)"
        )
    lines.extend(_unowned_lines(report))
    lines.extend(["", *_summary_table(report), "", "Top Critical/High:"])
    lines.extend(_top_lines(report, top))
    lines.append(
        "- Full classification: release-sbom artifact (grype-classified-<os>.md/.json)"
    )
    lines.append("")
    return "\n".join(lines)


def _markdown_section(
    label: str, group: list[Finding], location_limit: int
) -> list[str]:
    lines = [
        "",
        f"## {label} — {len(group)} findings "
        f"({sum(f.match_count for f in group)} matches)",
        "",
        "| Severity | Package | Version | IDs | Fix | Locations |",
        "|---|---|---|---|---|---|",
    ]
    for finding in group:
        local = "—"
        if finding.locations:
            local = "`" + "`, `".join(finding.locations[:location_limit]) + "`"
            if len(finding.locations) > location_limit:
                local += f" (+{len(finding.locations) - location_limit} more)"
        fix = (
            f"fixed: {', '.join(finding.fix_versions)}"
            if finding.fix_state == "fixed" and finding.fix_versions
            else (finding.fix_state or "unknown")
        )
        lines.append(
            f"| {finding.severity} | `{_cell(finding.package)}` | "
            f"`{_cell(finding.version)}` | {_cell(', '.join(finding.ids))} | "
            f"{_cell(fix)} | {local} |"
        )
    return lines


def render_markdown(report: TriageReport, *, location_limit: int = 3) -> str:
    totals = report.totals()
    versions = ", ".join(
        f"{name} {version}" for name, version in sorted(report.tool_versions.items())
    )
    lines = [
        "# Grype triage",
        "",
        f"- Platform: `{report.platform or 'unknown'}`",
        f"- Tools: {versions or 'unknown'}",
        f"- Unique findings: {totals['findings']} ({totals['matches']} matches)",
        f"- Critical/High: {totals['critical_high']} ({totals['fixable_critical_high']} fixable)",
    ]
    if not report.owner_map_available:
        lines.append(
            "- Wheel owner map: unavailable (bundle SBOM missing or malformed)"
        )
    lines.extend(_unowned_lines(report))
    groups: dict[tuple[str, str], list[Finding]] = {}
    for finding in report.findings:
        groups.setdefault((finding.origin, finding.detail), []).append(finding)
    for (origin, detail), group in groups.items():
        label = f"{origin}/{detail}" if detail else origin
        lines.extend(_markdown_section(label, group, location_limit))
    lines.append("")
    return "\n".join(lines)


def triage_to_dict(report: TriageReport) -> dict[str, Any]:
    return {
        "schema": "grype-triage/v1",
        "platform": report.platform,
        "tool_versions": report.tool_versions,
        "owner_map_available": report.owner_map_available,
        "totals": report.totals(),
        "origins": {
            row["origin"]: {
                "findings": row["findings"],
                "matches": row["matches"],
                "severity": row["severity"],
                "fixable_critical_high": row["fixable_critical_high"],
                "details": row["details"],
            }
            for row in report.origin_rollup()
        },
        "findings": [
            {
                "id": finding.id,
                "ids": list(finding.ids),
                "package": finding.package,
                "version": finding.version,
                "origin": finding.origin,
                "detail": finding.detail,
                "owner": finding.owner,
                "severity": finding.severity,
                "fix_state": finding.fix_state,
                "fix_versions": list(finding.fix_versions),
                "locations": list(finding.locations[:20]),
                "match_count": finding.match_count,
            }
            for finding in report.findings
        ],
    }
