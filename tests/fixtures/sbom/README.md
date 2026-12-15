# Release SBOM fixture provenance

Structural fixtures modelled on real tool output, used to test
`scripts/release_sbom.py` (component shapes, dependency graph, metadata paths).
They are **trimmed copies**, not the raw reports: the repository PHI/artifact
gate classifies license author names and long license text as possible PHI, so
only the schema structure and a few synthetic components are committed. The real
reports are the per-build `release-sbom-<os>` artifacts, never repository files.

The Syft sample keeps a runner-style absolute path in
`metadata.component.name` (placeholder `/Users/runner/work/repo/repo/...`) so the
detector and `--rewrite-prefix` tests exercise a real path-bearing field.

| File | Tool and version used to produce the shape | Command |
|---|---|---|
| `cyclonedx_env_raw.cdx.json` | `cyclonedx-bom 9.0.2` | `cyclonedx-py environment <scratch-venv>/bin/python --output-format JSON --output-reproducible -o <file>` |
| `pip_licenses_raw.md` | `pip-licenses 6.0.2` | `pip-licenses --python <scratch-venv>/bin/python --format=markdown --with-urls --with-authors --order=license` |
| `syft_bundle_raw.cdx.json` | `syft 1.57.2` (darwin/arm64, release SHA-256 `38afbcc03a9d9afac2d7572432fd2c435e051e03930582ea90f4710ffb515224`) | `syft dir:<absolute scratch-venv> -o cyclonedx-json=<file> --quiet` |
