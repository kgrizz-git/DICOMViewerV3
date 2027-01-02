"""Hounddog local-only advisory adapter."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .common import (
    PrivacyToolResult,
    ToolStatus,
    load_private_json,
    local_only_environment,
    prepare_private_report,
    protected_workspace,
    resolve_executable,
    run_command,
)

RELEASES_URL = "https://github.com/hounddogai/hounddog/releases/tag"


def run_hounddog(
    root: Path,
    *,
    config_path: Path,
    required_version: str,
    executable: str = "hounddog",
    timeout: float = 300,
) -> PrivacyToolResult:
    """Scan project source with no Git/SCM metadata and no cloud credential.

    Only ``required_version`` runs, because report fields and options change
    between releases. Another version is an error with an instruction; this
    never installs anything.
    """
    resolved = resolve_executable(executable)
    if resolved is None:
        return PrivacyToolResult("hounddog", ToolStatus.SKIP, reason="tool-missing")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        sources = _string_list(config, "data_elements")
        sinks = _string_list(config, "data_sinks")
    except (OSError, ValueError, json.JSONDecodeError):
        return PrivacyToolResult("hounddog", ToolStatus.ERROR, reason="config-invalid")

    with protected_workspace("dvv-hounddog-") as workspace:
        # Hounddog keeps source snippets in a local database; keep it in the
        # workspace so it is deleted with the report. ``--local`` already skips
        # the update check; the variable also covers ``--version``.
        environment = local_only_environment(
            {
                "HOUNDDOG_CLI_DATA_DIR": str(workspace / "data"),
                "HOUNDDOG_DISABLE_AUTOUPDATE": "1",
            }
        )
        version = _installed_version(resolved, environment, min(timeout, 10))
        if version != required_version:
            print(
                f"hounddog: found version {version}, but this project needs "
                f"{required_version}. Install it from {RELEASES_URL}/{required_version} "
                "and check it against SHA256SUMS. Nothing was scanned or installed.",
                file=sys.stderr,
            )
            return PrivacyToolResult(
                "hounddog", ToolStatus.ERROR, version=version, reason="version-mismatch"
            )
        report = workspace / "raw.json"
        prepare_private_report(report)
        command = [
            resolved,
            "scan",
            str(root / "src"),
            "--local",
            "--no-error-reports",
            "--no-git",
            "--no-color",
            "--no-tips",
            "--no-file-stats",
            "--output-format",
            "json",
            "--output-path",
            str(report),
        ]
        for source in sources:
            command.extend(("--include-data-element", source))
        for sink in sinks:
            command.extend(("--include-data-sink", sink))
        completed = run_command(
            command,
            timeout=timeout,
            cwd=root,
            environment=environment,
        )
        if completed.timed_out:
            return PrivacyToolResult(
                "hounddog", ToolStatus.ERROR, version=version, reason="timeout"
            )
        try:
            dataflows = _load_dataflows(report)
        except (OSError, ValueError, PermissionError, json.JSONDecodeError):
            return PrivacyToolResult(
                "hounddog", ToolStatus.ERROR, version=version, reason="report-invalid"
            )
        if completed.returncode != 0:
            return PrivacyToolResult(
                "hounddog", ToolStatus.ERROR, version=version, reason="tool-error"
            )
        # Informational flows count too: a record number written to a file is one.
        count = len(dataflows)
        status = ToolStatus.FINDINGS if count else ToolStatus.CLEAN
        return PrivacyToolResult(
            "hounddog",
            status,
            count,
            {"dataflow": count} if count else {},
            version,
            scanned_count=1,
        )


def _installed_version(
    executable: str, environment: dict[str, str], timeout: float
) -> str:
    completed = run_command(
        [executable, "--version"], timeout=timeout, environment=environment
    )
    version = completed.stdout.strip()
    # Compare the whole output, so a pre-release or an error text never matches.
    if completed.returncode != 0 or not re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", version):
        return "unknown"
    return version


def _load_dataflows(report: Path) -> list[object]:
    payload = load_private_json(report)
    if not isinstance(payload, dict):
        raise ValueError("report")
    format_version = payload.get("format_version")
    if type(format_version) is not int or format_version != 1:  # True == 1
        raise ValueError("format_version")
    dataflows = payload.get("dataflows")
    if not isinstance(dataflows, list):
        raise ValueError("dataflows")
    return dataflows


def _string_list(config: object, key: str) -> list[str]:
    if not isinstance(config, dict) or not isinstance(config.get(key), list):
        raise ValueError(key)
    values = config[key]
    if not all(isinstance(value, str) and value for value in values):
        raise ValueError(key)
    return list(values)
