# Exporting images & data

**Last updated:** 2027-01-02

The viewer can export your loaded images as **DICOM**, **PNG**, or **JPG**, with a hierarchical study/series/instance picker. This guide covers the main **Export Images** dialog. Other, more specialized exports (screenshots, cine, de-identified DICOM, tags, ROI statistics) have their own entry points and are cross-linked at the bottom.

## Opening the dialog

**File → Export…** (**Ctrl+E**) opens the **Export Images** dialog.

## Choosing a format

At the top, pick one **format** (PNG is the default):

| Format | What it writes |
|--------|----------------|
| **PNG** | Rendered 8-bit image of each selected instance, using the selected window/level, the focused pane's look-up table, and (optionally) overlays/ROIs. Lossless. |
| **JPG** | Same rendered image as PNG, but JPEG-compressed (smaller, lossy). |
| **DICOM** | The DICOM dataset(s) themselves — pixel data and tags. Window/level and overlay options do **not** apply; the file is a real DICOM instance, optionally de-identified. |

For DICOM export, the app writes the currently loaded in-memory dataset, including tag edits made in the tag viewer/editor. It does not directly save over the originally opened file unless you deliberately export to that same path and confirm the overwrite prompt.

The window/level, overlay, and resolution options below the format are only relevant to **PNG/JPG**; the de-identify option is only relevant to **DICOM**. The dialog enables and disables each group as you switch formats.

## PNG / JPG options

- **Window/Level (for PNG/JPG):**
  - **Use currently focused sub-window window/level** — renders with the window center/width you are viewing in the focused pane (the label shows the pane number and the current center/width, e.g. *sub-window 1 — 44/486*). This is the default when a viewer W/L is available.
  - **Use dataset default window/level** — renders with the window/level stored in the DICOM dataset.
- **Look-Up Table (for PNG/JPG):** the focused pane's active look-up table and image-invert state are baked into the render. To match the viewport, export the same image with the same window/level settings; choosing dataset default window/level may produce a different render. DICOM export does not bake in the LUT; it writes the DICOM pixel data.
- **Include overlays and ROIs (PNG/JPG only):** when checked (default), corner metadata overlays, ROIs, measurements, text, and arrows are drawn into the exported image. Uncheck for a clean image.
- **Resolution (PNG/JPG):** choose **Native resolution** (default), **1.5×**, **2×**, or **4×**. Larger exports are capped so the longest side stays at or under **8192 px** — any image that would exceed this is exported at a lower magnification automatically, and the completion message lists exactly which files were stepped down (e.g. *requested 4×, exported at 2×*). This matches the cap used by **Export Screenshots**.

> Annotation line/text sizes are formula-based and are **not** scaled with the export magnification, so they stay legible at every resolution.

> **Privacy:** PNG/JPG, screenshots, and cine output can contain image text or anything visible in overlays, annotations, or the application window. These formats are not de-identified; review the rendered output before sharing.

## DICOM option

- **De-identify DICOM metadata (DICOM only):** when checked, each exported DICOM is processed with the selected metadata de-identification settings before writing (the **Standard share** preset by default). Use **Options…** to choose a preset or toggle individual rules. Review the [de-identified export guide](USER_GUIDE_ANONYMIZATION.md) for limits, including identifying pixel content and the need for an organization-appropriate review before sharing. Unchecked, the DICOM is written as-is.

## Combine Slices (intensity projection)

If **Combine Slices** (AIP / MIP / MinIP) is enabled in the viewer, the dialog shows a note and exports use that projection with the configured number of slices combined, rather than single slices.

## Selecting what to export

The **Select Studies, Series, and Slices** tree lists everything loaded:

- **Study** → **Series N: description (modality)** → **Instance N**, with a **Count** column showing how many instances each level holds.
- Tick a checkbox at any level. Checking a study or series checks everything under it; a partially-selected parent shows a mixed (tri-state) check.
- **Select All** / **Deselect All** buttons toggle every item at once.
- The **Selected: N items** label tracks the running count.

## Output and running the export

- **Output Directory → Browse…** chooses the destination folder (the dialog remembers your last export folder for next time).
- Click **Export**. If any target files already exist you are warned and asked to confirm before overwriting.
- On success a summary reports how many files were written and where, plus any resolution step-downs. Errors are reported without exposing full file paths.

You must select at least one item **and** an output directory, or **Export** warns you.

## Other export paths

These are separate from the main Export Images dialog:

| Export | Where | Covered in |
|--------|-------|------------|
| Rendered **screenshots** of panes / whole window | **File → Export Screenshots…** | Captures what is visible, including any image text/overlays. [Hub → General viewing](USER_GUIDE.md#general-viewing-2d) |
| **3D view** (PNG / JPG / DICOM Secondary Capture) | **File → Save 3D View…**, or **Save Image…** / **Ctrl+S** in the 3D window | DICOM saves are de-identified by default. Custom preset names never appear in the output. [Saving the 3D view](USER_GUIDE_3D.md#saving-the-3d-view) |
| **MPR** as a derived DICOM series | **File → Save MPR as DICOM…** | Optional metadata de-identification. [MPR guide](USER_GUIDE_MPR.md) |
| **Cine** loop (GIF / AVI / MP4 / MPG) | **File → Export Cine As…** | Can include rendered image text, overlays, ROIs, and measurements. For AVI, MP4, and MPG, **Quality** is **Best** (default, much larger files), **Balanced**, or **Smaller file**; the last two smooth away fine image noise. GIF does not use it. **MPG** uses MPEG-2, which can stutter in some players for large or noisy frames; the dialog warns when MPG is selected and recommends **MP4**. [Hub → General viewing](USER_GUIDE.md#general-viewing-2d) |
| DICOM with metadata de-identification (dedicated dialog) | **File → De-identify & Export DICOM…** | [Metadata de-identification export](USER_GUIDE_ANONYMIZATION.md) |
| **DICOM tags** (CSV / TXT / XLSX) | **File → Export DICOM Tags…** (**Ctrl+Shift+T**) | May contain identifiers, including private-tag values. [Hub → DICOM tags](USER_GUIDE.md) · [Tag export dialog](#dicom-tag-export-dialog) |
| **ROI statistics** & measurements | **Tools → Export ROI Statistics…** | Review the output filename before sharing; defaults can include an accession number or patient ID. [Measurements & annotations](USER_GUIDE_ANNOTATIONS.md) |

## DICOM tag export dialog

**File → Export DICOM Tags…** (**Ctrl+Shift+T**) opens a two-pane dialog: studies/series on the left, tags on the right.

> **Privacy:** Tag export is not a de-identification workflow. Selected fields, including private tags when enabled, can contain patient or other identifying information.

- **Studies** start **collapsed** so large loads stay compact; expand what you need.
- **Select All** / **Deselect All** buttons and the **Select All** checkbox above the tag tree apply only to **visible** leaf tags (the search filter is respected). Sequence/Item parent rows stay independently checkable when you want a summary column.
- The bottom label shows how many tags are selected (`No tags selected` / `1 tag selected` / `N tags selected`).
- **Presets:** choosing a preset in the dropdown **loads it immediately** (browsing names in the list applies the selection — it is no longer browse-only). Use **Reload** to discard unsaved tag-check edits and re-apply the currently selected preset. **Save** overwrites the selected preset; **Save As…** creates a new named preset. Saving always keeps every checked tag, including ones hidden by the current filter.
- **Bulk preset files:** **File → Export Tag Presets…** writes all saved tag-export presets to a JSON file. **File → Import Tag Presets…** merges presets from a JSON file into the app; presets whose names already exist are skipped (no overwrite). This is separate from **Save** / **Save As…** inside the export dialog.

---

See also: [USER_GUIDE.md](USER_GUIDE.md) (hub) · [USER_GUIDE_ANONYMIZATION.md](USER_GUIDE_ANONYMIZATION.md) · [USER_GUIDE_ANNOTATIONS.md](USER_GUIDE_ANNOTATIONS.md) · [USER_GUIDE_SHORTCUTS.md](USER_GUIDE_SHORTCUTS.md).
