# Configuration and preferences

**Last updated:** 2026-12-27

This guide describes **where** to change behavior that is saved between sessions. It complements the **[User guide hub](USER_GUIDE.md)** (workflows and features). For pane, slice-sync, and slice-location-line behavior that overlaps with this guide, see [Multi-window layouts & navigation](USER_GUIDE_LAYOUTS.md); for the keyboard shortcuts that drive these menus, see [Keyboard shortcuts](USER_GUIDE_SHORTCUTS.md).

## Edit → Settings…

Open **Edit → Settings…** for cross-cutting preferences that are **not** under the View menu.

The dialog explains that **overlay** density and tag lists live under **View → Overlay Settings** and **View → Overlay Tags Configuration**; **annotation** defaults under **View → Annotation Options**; **privacy** under **View → Privacy Mode**.

### MPR Limits

The **MPR Limits** group caps how many MPRs you can keep at once. See [Limits and memory](USER_GUIDE_MPR.md#limits-and-memory) in the MPR guide for what counts and the messages you will see.

| Control | Meaning |
|--------|---------|
| **Maximum MPR sessions** | Independently built MPRs, including detached ones and builds in progress. Default **8**. |
| **Maximum MPR views** | Windows and navigator tiles showing those MPRs (duplicates share their MPR's volume). Default **16**; never lower than the session limit. |

Both values are saved together when you press **OK**, in the ordinary settings file (not in the privacy-storage group). They take effect for the next MPR or duplicate you create, without a restart. Lowering a limit never closes an existing MPR. The memory figure shown when you create an MPR is an approximate estimate, not a limit.

### Local study index (encrypted)

The **Local study index (encrypted)** group stores metadata and file paths about studies you open so they can be browsed or searched locally. It does not store the DICOM images (MVP behavior may evolve—see **Advanced** below).

| Control | Meaning |
|--------|---------|
| **After opening files** | **Ask each time** (the default) asks after a successful open whether to add the files to the index. **Always add to the index** or **Never add to the index** records your answer, the same as **Always add** or **Never add** in that question. Choose **Ask each time** to be asked again after you have chosen **Always** or **Never**. |
| **Database file** | Path to the encrypted SQLite database file. **Browse…** chooses a path; **Use default** clears the field so the app uses its default, normally under the private storage folder. An existing legacy index next to the settings file is kept while no database exists in the new default location; **Use default** does not move it. Settings shows the path in use. |
| Hint text in the dialog | The database is encrypted with **SQLCipher**. The encryption key is stored in the **OS credential manager**, not in the JSON config file. |

**Study index browser:** **File → Open Study Index…** or toolbar **Index**. **Search all text** runs SQLite **FTS5** over indexed header fields (patient name/ID, accession, study and series description, modality, UIDs). It is combined with the per-field filters using **AND** (leave quick search empty to use only those filters). The first time you open an existing pre-FTS index database after upgrading the app, the index migrates automatically (schema v2).

**Privacy:** Indexed metadata reflects what was read from DICOM files; use **Privacy mode** when presenting the UI to others, and treat the database file as **sensitive**—protect backups accordingly.

**Advanced (design / roadmap):** A local study database and indexing plan exists in the developer documentation; it is developer-oriented background and not required for day-to-day use.

## Where settings are saved on disk

Preferences are persisted as **JSON** (merged with built-in defaults on startup). The file is named **`dicom_viewer_config.json`** and lives in the application data folder:

- **Windows:** `%APPDATA%\DICOMViewerV3\`
- **macOS / Linux:** `~/.config/DICOMViewerV3/`

Do not edit the JSON by hand unless you know the schema; invalid files fall back to defaults with a console warning.

## View → Overlay Settings…

**View → Overlay Settings…** opens the **Overlay Settings** dialog (window title **Overlay Settings**). Groups include:

- **Overlay Settings** — font size, family, variant, and text color for corner/metadata overlay text.
- **Viewer Overlay Elements** — scale markers and patient direction labels (show/hide, colors, sizes, tick intervals). The same show/hide and color actions are also available directly under the **View** menu: **View → Show Scale Markers**, **View → Scale Markers Color...**, **View → Show Direction Labels**, and **View → Direction Labels Color...**. Related View-menu layout controls (slice sync, slice location lines, side panes) are documented in [USER_GUIDE_LAYOUTS.md](USER_GUIDE_LAYOUTS.md).
- **Slice Location Lines** (UI menu: **View → Show Slice Location Lines**) — how slice-location lines are drawn (mode and width), including centre line vs slab begin/end boundaries, plus slice-sync strip height where applicable. See [USER_GUIDE_LAYOUTS.md](USER_GUIDE_LAYOUTS.md#show-slice-location-lines) for the View-menu toggles.

Changes apply to the live view (with cancel restoring prior values). These map to keys under the **overlay** and related sections of the JSON config (see `OverlayConfigMixin` and related getters in `src/utils/config_manager.py`).

## View → Overlay Tags Configuration…

**View → Overlay Tags Configuration…** controls which DICOM tags appear in **Simple** vs **Detailed** corner overlays, default overlay density, and **Detailed-only** extras. Persisted keys include **`overlay_mode`**, **`overlay_tags`**, and **`overlay_tags_detailed_extra`**. Full behavior is described in **[USER_GUIDE.md](USER_GUIDE.md)** under **Corner overlays**.

## View → Annotation Options…

**View → Annotation Options…** (**Annotation Options** dialog) groups:

- **ROI Settings** — ROI line/font appearance defaults.
- **ROI Statistics Visibility** — which statistics appear in the panel and exports.
- **Measurement Settings** — measurement line/font defaults.
- **Text Annotation Settings** / **Arrow Annotation Settings** — annotation tool appearance.

These align with **`roi_*`**, **`measurement_*`**, and **`arrow_annotation_*`** keys (see `src/utils/config/` mixins).

## Other persisted domains (no single “Settings” dialog)

The following are saved in the same JSON file but are usually changed from toolbars, menus, or dedicated feature dialogs (not **Edit → Settings…**):

| Area | Examples of keys / UI |
|------|------------------------|
| Paths | **`last_path`**, **`last_export_path`**, **`last_pylinac_output_path`**, **`recent_files`** |
| Display | **`theme`**, **`scroll_wheel_mode`**, **`privacy_view_enabled`**, **`smooth_image_when_zoomed`**, navigator options, histogram projection toggle |
| Window / Level | **`wl_user_presets`** — list of custom presets; each entry: **`name`** (string), **`modality`** (`CT`, `MR`, …, or **`ANY`**), **`center`** / **`width`** (float), **`is_rescaled`** (bool: `true` = HU/calibrated, `false` = raw pixels). Managed via **Manage W/L Presets…** (W/L menus or **Edit → Settings…**). Built-in modality presets are not stored in config. |
| Layout | **`multi_window_layout`**, **`view_slot_order`** |
| Cine | **`cine_default_speed`**, **`cine_default_loop`** |
| Metadata panel | **`metadata_panel_column_widths`** |
| Tag export | **`tag_export_*`** presets (managed in the tag export UI) |
| Customizations | Bulk **File → Import Customizations…** / **File → Export Customizations…** (JSON covering overlay, annotation, metadata columns, and theme sections when present) |
| Slice sync | **`slice_sync_enabled`**, **`slice_sync_groups`**, slice-location line visibility flags (**View → Slice Sync** / **View → Show Slice Location Lines**) |
| ACR / pylinac | **`acr_mri_low_contrast_*`**, **`acr_qa_vanilla_pylinac`**, **`acr_qa_embed_module_images_in_xlsx`** (default **true** — when on, XLSX **Images** sheet embeds per-module PNGs for PDF-parity output; unchecking skips the sheet. Set from the ACR CT / ACR MRI / CT batch options dialogs.) |
| MPR | **`mpr_cache_max_mb`**; **`mpr_session_cap`** and **`mpr_view_cap`** (**Edit → Settings… → MPR Limits**; defaults 8 and 16) |
| Look-up tables | **`show_lut_pane_label`** (**View → Show LUT Label**, default **true**); **`lut_defaults_by_modality`** — the starting LUT per modality, set with **Use as Default for** on the Look-Up Table menu. Saved LUTs themselves are kept in a separate **`custom_luts.json`** next to this file. |
| 3D volume render | Requires **VTK** (`vtk` package); not a persisted Settings field — launched from toolbar **3D View** or **Tools → 3D Volume Render…** |
| Study index browser | **`study_index_browser_column_order`** (column layout in the index UI when present) |
| Study index — auto-add on open | **`study_index_auto_add_on_open`** — when enabled, completed folder/file loads are indexed in the background. If you **cancel** a load after some files were read, those files may appear in the viewer but are **not** written to the index (status bar: *Study index update skipped*; centered warning toast: *Folder loading canceled — study not added to index*). Opening a study from the index rescans its **study folder** on disk when that folder still exists (not only the paths stored at index time). |

For key-level detail, developers can inspect **`src/utils/config_manager.py`** (`default_config`) and the mixins under **`src/utils/config/`**.

## Import & export customizations

**File → Export Customizations…** writes a JSON file of visual/UI customization sections (for example overlay tags and appearance, annotation defaults, metadata panel column widths, and theme when present). **File → Import Customizations…** merges sections from a previously exported JSON into the live config and applies them immediately. Unparseable or invalid JSON produces an error dialog; files with missing sections merge only the sections present. Review exports before sharing (they are not a de-identification workflow).

## View menu and related dialogs

Many visual and interaction options open dedicated dialogs (persisted in config). Use the **View** menu and image **right-click** menus in the running app; narrative documentation is in **[USER_GUIDE.md](USER_GUIDE.md)** (for example corner overlays, themes, layout, scroll-wheel mode).

### Theme (View → Theme)

**View → Theme → Light** / **View → Theme → Dark** switches the application theme. Your choice is saved between launches and is part of the bulk **File → Export Customizations… / Import Customizations…** JSON when present.

### Image smoothing

**View → Image Smoothing** (also available from the image right-click menu) is enabled by default for a new profile or when an older profile has no saved smoothing preference. Your choice is then saved between launches.

Smoothing affects the on-screen image when it is scaled. While you are actively zooming or panning, the viewer temporarily uses fast, blocky scaling for responsiveness; after a brief idle delay (about 300 ms), it returns to smooth scaling when the option is enabled. It does not modify the source DICOM data.

The in-window slice/frame slider is controlled from **View → In-Window Slice/Frame Slider**. Use **Show In-Window Slice/Frame Slider** to show or hide it, then use **Placement** and **Direction** to choose the edge and whether the first slice/frame appears at the left/bottom edge or the right/top edge.

## In-app documentation URLs (forks and releases)

**Help → Documentation** and links inside **Help → Quick Start Guide** use the GitHub base URL in `src/utils/doc_urls.py` (`USER_DOCS_GITHUB_PREFIX`). Forks or private builds should point that constant at the correct branch or tree. Release-matched documentation policy is described in the developer release documentation.
