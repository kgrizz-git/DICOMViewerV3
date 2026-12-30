# Third-party licenses

The license texts for the libraries, fonts, and icons inside the packaged apps. This folder ships in every build.

- **`*.txt` here:** texts that the installed Python packages leave out, such as those for Qt and for the projects inside VTK, ITK, and GDCM. Each file says where its text came from.
- **`INDEX.txt`, `python/`, and `linux/`:** added by the build. They list every packaged component and hold the texts from the Python packages and, on Linux, from the Ubuntu system libraries.

Fonts keep their license beside them in `resources/fonts/`. FFmpeg keeps its license in the app's `ffmpeg/` folder, with details in `../FFMPEG_LGPL_BUNDLED_NOTICE.md`.

`scripts/collect_bundled_licenses.py` does the collecting and maps packages to these files. In CI the build stops if it packages a component that has no text here or isn't in `requirements.txt`.

## Known limits

- Some texts come from a slightly different release than the one in the app. Check them when Qt, VTK, SimpleITK, or python-gdcm changes version.
- The Rust libraries compiled into `pydantic-core` and `cryptography` are listed only in those packages' own bills of materials.

## Changing a text

These texts name their authors, which the repository's patient-data check (`scripts/check_no_phi_artifacts.py`) can't tell from patient names. Each reviewed file is listed with its hash in `security/approved-phi-text-exceptions.json`. After a change, read the lines that the check reports, and update the hash only if every one is an author or project.
