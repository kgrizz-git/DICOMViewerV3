# Privacy policy

**Last updated:** 2026-12-27

This policy describes what Radish DICOM Viewer does with information on the computer where you run it. The developer is Kevin Grizzard. The public project page is [github.com/kgrizz-git/DICOMViewerV3](https://github.com/kgrizz-git/DICOMViewerV3). The startup disclaimer, **Help → About**, the README, and this user guide link to this page.

## What the developer receives

The app does not send study data, patient data, usage data, or crash reports to the developer. There is no account, no advertising, and no telemetry. The app does not collect support messages on its own.

This version has no crash or bug report upload. If a later version offers that, this policy will be updated before that version ships, and nothing will be sent unless you choose to send it.

## What the app reads

The app opens DICOM files and folders that you choose. Those files can contain personal information, including patient names, identifiers, dates, and images. The app reads that information so it can display the study on your computer. It does not upload the files to the developer.

The files stay where you stored them. That place can be a local disk, a network drive, or a folder that another program syncs to a cloud service. The app does not control those other copies.

You are responsible for the studies you open, and for any copy you export or share.

## What the app stores

The app writes its own settings, index, cache, and logs on this computer. It does not send those files to the developer. A backup tool, a sync client, or the operating system can still copy files from this computer. Those copies follow that other program’s rules. **Edit → Settings…** shows the location of each store on this installation. A packaged install, such as a Microsoft Store package, can place some of these files in that package’s private folder instead of the usual folder.

| Store | What it holds | Where it usually lives | How long it stays |
| --- | --- | --- | --- |
| Settings and remembered folders | Preferences, up to 20 recent inputs, and the last input, export, and report folders. These paths are not encrypted. | Windows: `%APPDATA%\DICOMViewerV3\`. macOS and Linux: `~/.config/DICOMViewerV3/`. The settings file is `dicom_viewer_config.json`. Saved look-up tables are in `custom_luts.json` in the same folder. | Until you change or clear them. |
| Local study index | Metadata read from studies you choose to index, including patient name, patient ID, descriptions, and file paths. The index does not store DICOM images. The database is encrypted with SQLCipher. The key is stored in the operating system credential manager, not in the settings file. Indexing is off until you add a study. **After opening files** defaults to **Ask each time**. | The path shown in Settings. The default is under the private storage folder for this app, except that an upgraded installation keeps an existing database next to the settings file while no database exists in the new default location. | Until you remove studies or clear the index. |
| MPR cache | Reconstructed pixel arrays and a small metadata file, kept only if you turn **Enable persistent MPR cache** on. The cache files are compressed. They are not encrypted. The cache is off until you opt in. | The location shown in Settings. | Until you clear it, or turn the cache off. The cache also has a size limit. |
| Redacted diagnostics | Operation categories and similar structural notes. Redaction is applied before a line is written, so the log is meant to omit patient values, file names, and paths. Diagnostics are off until you turn **Enable redacted diagnostics** on. | The location shown in Settings. | While diagnostics are on, entries older than 7 days are removed when the app starts or when a new entry is written. The file is also capped at 2 MiB. Turning diagnostics off stops new entries and leaves the existing log in place. **Clear diagnostics now** deletes it. |

**Privacy Mode** masks patient-related text on screen. If an export includes overlays, that same masking is applied to the overlay text. It does not encrypt files, remove DICOM metadata or burned-in pixels, or clear the stores above.

While a study is open, the app also keeps images and metadata in memory. Closing the study or quitting the app releases that memory for reuse. That is not a secure wipe of RAM. The operating system can also record crash information on its own. That recording is outside this app.

Cine export and QA analysis can also write temporary files in the operating system temporary folder. Those files can include rendered images and temporary QA report PDFs. A temporary QA report can include the study UID and the series UID. Some of those files are deleted when the analysis or export finishes. Batch QA keeps its temporary images until you close the batch result window. A crash or forced quit can leave temporary files behind.

## What you choose to export

Exports, screenshots, cine files, QA reports, and an exported study index go only to a folder you choose. Some of those files can contain identifying information. An exported study index is an unencrypted CSV. It can contain patient identifiers, other clinical metadata, and file paths. It does not contain pixel data. PNG, JPG, screenshot, and cine exports are not de-identified. DICOM de-identification removes selected metadata only. It does not remove text burned into the pixels. Review an export before you share it. See [De-identification](USER_GUIDE_ANONYMIZATION.md) and [Export](USER_GUIDE_EXPORT.md).

## Network use

The app does not contact a server to open or display a study.

Opening a study from a network drive or a cloud-synced folder uses the access that folder already has. The app still does not upload the study to the developer.

A network request happens only when you ask for one. **Help → Documentation** opens the bundled guide when the release includes it. Otherwise it opens the guide on GitHub. Links in **Help → About** and the disclaimer can also open the privacy policy or GitHub in your browser. **Help → Quick Start Guide** opens bundled user-guide pages when the release includes them; otherwise it opens the GitHub copies in your browser. Those sites receive the usual information a website receives when you visit, such as your IP address. Their own privacy policies apply. The app does not attach study data to those visits.

If you report a problem on [GitHub Issues](https://github.com/kgrizz-git/DICOMViewerV3/issues), GitHub receives whatever you type or attach. That message is information you choose to submit. The app does not send it. Do not include patient data.

## Your controls

In **Edit → Settings…** you can:

- Choose whether opened studies are added to the local index, and clear the index with **Clear index now…**.
- Turn the MPR cache on or off, and clear it with **Clear MPR cache now**.
- Clear remembered folders with **Clear remembered locations now**. You can also edit the recent list from **File → Edit Recent List…**.
- Turn redacted diagnostics on or off, and clear them with **Clear diagnostics now**.

**File → Open Study Index…** can remove selected studies from the index. Removing a study from the index does not delete the DICOM files.

To see the information the app has stored, open the study in the app, or open the study index. The settings file and the index location are shown in Settings.

Clearing a store deletes the files this app keeps for that store. The delete is an ordinary file delete. It does not remove the original DICOM files, exports you saved, or copies made by a backup or sync tool. Deleting the app does not always delete these folders. Clear the stores in Settings, or delete the folders shown there, if you want those app files removed from the computer.

## Changes

If the app starts collecting or sending information, this page will be updated before that version is released. The date at the top is the date of the current text.

## Contact

The app does not send questions or support requests to the developer. Questions about this policy can be filed on [GitHub Issues](https://github.com/kgrizz-git/DICOMViewerV3/issues). A GitHub issue is public. Do not include patient data, study files, or other identifying information in a public issue.
