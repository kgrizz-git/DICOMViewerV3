# Qt Advisories and the Viewer

**Last reviewed:** 2027-01-01

**Version reviewed:** PySide6 `6.11.3`, with the app code in `src/` at commit `62140c2`.

PySide6 is pinned to 6.11.3 because 6.12.0 and 6.12.1 need macOS 26 (see the comment in [`requirements.in`](../requirements.in)). Qt lists 18 published flaws that affect 6.11.3. This page records which ones, and whether a route to them was found in the viewer.

**Result: no route was found to any of the 18.** That is not a statement that they are harmless or that no route exists. The review read and searched the code; nothing was tested with an exploit. It covers Qt's published flaws only, not the viewer's own code or other dependencies.

## The 18 flaws

Affected versions are from [Qt's security advisories](https://www.qt.io/security-advisories), read from a copy dated 2026-12-31. "Yes" under 6.12.1 means that moving to it would not fix the flaw.

| Flaw | What goes wrong | Also in 6.12.1 | Why no route was found |
|---|---|---|---|
| CVE-2026-124650 | A crafted color font overflows the stack | Yes | The app registers only its own bundled TrueType files (`src/utils/bundled_fonts.py`) and otherwise uses fonts installed on the system. It has no font import. |
| CVE-2026-124632 | A crafted bitmap font can expose memory | Yes | Same as above. |
| CVE-2026-124670 | A malformed font collection is read out of bounds on Windows | No | Same as above. Qt also says its default Windows setup since 6.8 is not affected. |
| CVE-2026-141946 | `createAlphaMask()` in `QImage` writes out of bounds with the `DiffuseAlphaDither` flag | No | DICOM pixels do reach `QImage`, but `src/` never calls that function, never uses that flag, and never asks for a pixmap mask. |
| CVE-2026-134944 | `QFileInfo::isJunction` and `isSymLink` misjudge some Windows folder links | Yes | `src/` does not call `QFileInfo` itself. File choosers use `QFileDialog`, and nothing in `src/` turns off the system's own dialogs, so Windows should show its native one — **conditional**: if Windows ever shows Qt's non-native file dialog instead (a platform fallback, a future `DontUseNativeDialog` flag, or a headless/test configuration that forces the widget dialog), that dialog's own folder browsing uses `QFileInfo`-style filesystem access and the junction/symlink misjudgment becomes reachable through picking a folder link; re-check the dialog path before claiming no route then. |
| CVE-2026-131915 | A `QXmlStreamReader` reused for several documents keeps old state | No | `src/` does not use it. Qt's SVG code reads XML internally; it is expected to start a new reader for each document, but that was not traced. |
| CVE-2026-15037 | QDom writes text that can inject XML | No | Qt XML is not used. |
| CVE-2026-116337 | An HTTP response uses up memory | No | Qt Network is not used. Web links open in the system browser. |
| CVE-2026-134929 | Use after free in a Brotli-compressed HTTP response | No | Qt Network is not used. |
| CVE-2026-134930 | Crash in a Brotli-compressed HTTP response | No | Qt Network is not used. |
| CVE-2026-123706 | Qt Quick `VectorImage` writes out of bounds for some SVG files | No | Qt Quick is not used. |
| CVE-2026-118968 | A crafted WAV file uses up memory | No | Qt Multimedia is not used. |
| CVE-2026-124750 | Qt WebEngine accepts certificates from compromised authorities | No | Qt WebEngine is not used. |
| CVE-2026-114369 | A WebSocket handshake uses too much CPU | No | Qt WebSockets is not used. |
| CVE-2026-150057 | Qt HTTP Server uses up memory on large requests | Yes | The app runs no server. |
| CVE-2026-149259 | A Qt Remote Objects server does not check client input | Yes | Qt Remote Objects and Qt Interface Framework are not used. |
| CVE-2026-149248 | Memory corruption in Qt Interface Framework models | Yes | Qt Interface Framework is not used. |
| CVE-2026-120973 | Crafted NFC data crashes Qt NFC | No | Qt NFC is not used. |

"Not used" means that `src/` does not import it. The app's only direct Qt imports are `QtCore`, `QtGui`, `QtWidgets`, and `QtSvg`. A packaged build can still contain other Qt libraries that nothing in the app calls.

## What 6.12 would change

- **Gain:** 6.12.1 fixes 12 of the 18. The other six are waiting for 6.12.2 or later. 6.11.3 is the last 6.11 release, so later fixes will not reach this pin.
- **Cost:** the Mac app would need macOS 26 instead of macOS 15.

Revisit the pin when a PySide6 6.12 or later release is built for macOS 15, or sooner if a flaw with a route to the viewer is found.

## What makes this review out of date

- The app starts using another Qt module, or one of the functions named above.
- The way fonts, SVG, or other content from a user's files reaches Qt changes.
- Qt publishes a new advisory, above all for Qt Core, GUI, Widgets, or SVG.
- The PySide6 pin changes.

## How to recheck

Do this before each release, and when Qt publishes an advisory. Python scanners will probably miss Qt flaws: on the review date PyPI listed no vulnerabilities for PySide6 6.11.3, so Dependabot and `pip-audit` may stay silent.

1. Read [Qt's security advisories](https://www.qt.io/security-advisories) for entries that affect the pinned version. Qt has deprecated its older wiki list, which lacks most of the flaws above.
2. List the Qt modules the app imports, and look into any new one:

   ```bash
   grep -rhoE "(from|import) PySide6\.[A-Za-z]+" --include="*.py" src | sort | uniq -c
   ```

3. Search `src/` for the function or class that each new advisory names, then follow what data reaches it.
4. Check that system file dialogs are still on. This should print nothing:

   ```bash
   grep -rnE "DontUseNativeDialog" --include="*.py" src
   ```

5. Update the table, the version, the commit, and the date at the top.
