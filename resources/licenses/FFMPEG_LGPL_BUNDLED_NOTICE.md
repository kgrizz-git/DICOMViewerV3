# Bundled FFmpeg (LGPL) — packager notice

Frozen Radish DICOM Viewer builds may ship a static **FFmpeg 9.1** CLI built from the official source release:

- **Tarball:** https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz
- **SHA-256:** `1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433`

The official release tarball is PGP-signed (`ffmpeg-9.1.tar.xz.asc`); its signature was verified with the ffmpeg.org release signing key `FCF986EA15E6E293A5644F10B4322F04D67658D8` on 2026-12-15 before the SHA-256 above was pinned in `scripts/build_lgpl_ffmpeg.py`.

**Configure line** (same as `scripts/build_lgpl_ffmpeg.py`):

```text
./configure --disable-gpl --disable-nonfree --disable-autodetect --disable-ffplay --disable-ffprobe --disable-doc --disable-debug
```

The **GNU LGPL** license text for this executable is **`COPYING.LGPLv2.1`** (and **`COPYING.LGPLv3`** only when the built binary’s `ffmpeg -version` configuration includes `--enable-version3`). Those files are taken from the verified tarball at build time, staged under `build/ffmpeg-lgpl/`, and bundled next to `ffmpeg` / `ffmpeg.exe` under `ffmpeg/` in PyInstaller output when the LGPL build step has been run.

For the rolling third-party attribution table and Python dependency licenses, regenerate and bundle **`THIRD_PARTY_LICENSES.md`** at release time (`python scripts/generate_third_party_licenses.py --release`). That file is generated and gitignored; do not commit it to this repository.

**Unfrozen development** may still use the **GPL** FFmpeg binary from the pinned `imageio-ffmpeg` wheel; frozen `dist/` trees must not contain `imageio_ffmpeg/binaries/ffmpeg*`.
