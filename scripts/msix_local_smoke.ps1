<#
.SYNOPSIS
  Phase 2 runbook for the DICOM Viewer V3 MSIX prototype (maintainer's Windows VM).

.DESCRIPTION
  Companion to dev-docs/plans/supporting/MSIX_PACKAGING_PROTOTYPE_PLAN.md (Phase 2).
  Given the folder holding the downloaded CI artifact (DICOMViewerV3.msix, prototype.cer),
  this script:
    1. Imports prototype.cer (PUBLIC certificate only) into LocalMachine\TrustedPeople
       (requires an elevated PowerShell; the script checks and explains).
    2. Installs the package and launches it through the AppUserModelId (package identity).
    3. Waits for the main window title and records present/absent.
    4. Records whether config, private storage and custom-LUT files land at the real path
       or the package-private redirect.
    5. Snapshots InstallLocation (relative path + size) before and after the session.
    6. Walks you through the manual checklist (y/n/s per item) and writes
       msix-phase2-results-<timestamp>.txt into the artifact folder.
    7. Offers uninstall.

  Safety: no network calls. It never opens, lists or reads DICOM data; when you do the manual
  checklist, use reviewed de-identified fixtures only. It records only fixed strings and
  booleans (no raw app output, no usernames, no file contents). Review the results file
  before sharing it.

.PARAMETER ArtifactDir
  Folder containing DICOMViewerV3.msix and prototype.cer.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\msix_local_smoke.ps1 -ArtifactDir C:\msix-artifact
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string]$ArtifactDir
)

$ErrorActionPreference = 'Stop'

# ---- Preconditions --------------------------------------------------------------------------
$msix = Join-Path $ArtifactDir 'DICOMViewerV3.msix'
$cer = Join-Path $ArtifactDir 'prototype.cer'
foreach ($f in @($msix, $cer)) {
  if (-not (Test-Path $f)) { throw "Missing required artifact file: $f" }
}

# Importing into LocalMachine\TrustedPeople needs administrator rights.
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Output 'This script must run in an elevated (Run as administrator) PowerShell.'
  Write-Output 'Reason: trusting the prototype certificate writes to Cert:\LocalMachine\TrustedPeople.'
  exit 1
}

# One timestamped results file per run, so reruns never overwrite earlier results.
$resultsFile = Join-Path $ArtifactDir ("msix-phase2-results-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
function Record([string]$line) {
  $line | Out-File -FilePath $resultsFile -Encoding utf8 -Append
  Write-Output $line
}
Record "phase2_run: $(Get-Date -Format 'yyyy-MM-dd')"

# Relative path + size listing of the real package install directory. Comparing two snapshots
# proves the file list and sizes are unchanged. It does NOT detect virtualized writes
# (redirected elsewhere) or same-size overwrites; use Process Monitor for those.
function Get-DirSnapshot([string]$dir) {
  $root = (Resolve-Path $dir).Path.TrimEnd('\')
  @(Get-ChildItem -Path $root -Recurse -File -Force -ErrorAction SilentlyContinue |
    ForEach-Object { '{0}|{1}' -f $_.FullName.Substring($root.Length), $_.Length } | Sort-Object)
}

# Returns 'package-private-redirect', 'real-path' or 'none' for a given subpath.
# $realBase is the real folder root (e.g. APPDATA); $redirectBase is the package LocalCache root.
function Find-StorageLocation([string]$realBase, [string]$redirectBase, [string]$sub) {
  if (Test-Path (Join-Path $redirectBase $sub)) { return 'package-private-redirect' }
  if (Test-Path (Join-Path $realBase $sub)) { return 'real-path' }
  return 'none'
}

# ---- 1. Trust the public certificate, install -----------------------------------------------
Import-Certificate -FilePath $cer -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople' | Out-Null
Record 'certificate_imported: True'

# A previous run may have left the package installed: offer reuse or a clean reinstall.
$existing = Get-AppxPackage -Name 'DICOMViewerV3*' | Select-Object -First 1
$doInstall = $true
if ($existing) {
  Write-Output 'DICOMViewerV3 is already installed.'
  do { $ans = (Read-Host 'Reuse the installed package (r) or remove and reinstall (c)?').Trim().ToLower() } until ($ans -in @('r', 'c'))
  if ($ans -eq 'r') { $doInstall = $false }
  else {
    try { Remove-AppxPackage -Package $existing.PackageFullName -ErrorAction Stop; Record 'preexisting_package: removed' }
    catch { Record 'preexisting_package: remove-failed'; throw 'Could not remove the existing package' }
  }
}
if ($doInstall) { Add-AppxPackage -Path $msix -ErrorAction Stop }
$pkg = Get-AppxPackage -Name 'DICOMViewerV3*' | Select-Object -First 1
if (-not $pkg) { throw 'Package not found after install' }
Record "package_full_name: $($pkg.PackageFullName)"
$installBefore = Get-DirSnapshot $pkg.InstallLocation

# ---- 2. Launch via AppUserModelId -----------------------------------------------------------
$pfn = $pkg.PackageFamilyName
Start-Process "shell:AppsFolder\$pfn!DICOMViewerV3"
$installPrefix = $pkg.InstallLocation.TrimEnd('\') + '\'
# Select the process by install-location path prefix (as CI does), not by name only.
function Get-PackagedProcess {
  Get-Process -Name 'DICOMViewerV3' -ErrorAction SilentlyContinue | Where-Object {
    try { $_.Path -and $_.Path.StartsWith($installPrefix, [StringComparison]::OrdinalIgnoreCase) } catch { $false }
  }
}

# ---- 3. Wait for the main window title (up to 60 s) -----------------------------------------
$title = ''
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline -and -not $title) {
  Start-Sleep -Seconds 1
  $p = Get-PackagedProcess | Select-Object -First 1
  if ($p) { $p.Refresh(); $title = $p.MainWindowTitle }
}
Record "main_window_title: $(if ($title) { 'present' } else { 'absent' })"

# ---- 4. Where do config / private storage / custom LUTs land? ------------------------------
# ConfigManager uses %APPDATA%\DICOMViewerV3; private storage uses %LOCALAPPDATA%\DICOMViewerV3
# (src/utils/privacy/safe_storage.py). The package redirect lives under
# %LOCALAPPDATA%\Packages\<PackageFamilyName>\LocalCache\{Roaming,Local}.
$cache = Join-Path $env:LOCALAPPDATA "Packages\$pfn\LocalCache"
function Report-Locations([string]$prefix) {
  Record "${prefix}config_location: $(Find-StorageLocation $env:APPDATA (Join-Path $cache 'Roaming') 'DICOMViewerV3')"
  # get_private_app_dir('private-storage') -> <LOCALAPPDATA>\DICOMViewerV3\private-storage
  Record "${prefix}private_storage_location: $(Find-StorageLocation $env:LOCALAPPDATA (Join-Path $cache 'Local') 'DICOMViewerV3\private-storage')"
  Record "${prefix}custom_luts_location: $(Find-StorageLocation $env:APPDATA (Join-Path $cache 'Roaming') 'DICOMViewerV3\custom_luts.json')"
}
Report-Locations 'pre_'

# ---- 5/6. Manual checklist (y = pass, n = fail, s = skipped / not run) ----------------------
Write-Output ''
Write-Output 'The app is running. Use reviewed, de-identified fixtures only (test-DICOM-data/).'
Write-Output 'Do each item in the app, then answer: y = pass, n = fail, s = skipped.'
$items = @(
  'launch-window-title-correct',
  'open-folder-assign-series-navigator-thumbnails',
  'mpr-build-from-ct-and-save',
  '3d-view-first-paint',
  'cine-export-mp4-ffmpeg-spawn',
  'export-png-and-dicom-sc-roi-histogram',
  'config-persists-across-restart',
  'custom-luts-persist',
  'study-index-private-storage-and-mpr-cache-location'
)
foreach ($item in $items) {
  do { $ans = (Read-Host "[$item] y/n/s").Trim().ToLower() } until ($ans -in @('y', 'n', 's'))
  Record "checklist_${item}: $ans"
}
# The diagnostics log cannot be produced by the standard build (all DEBUG_* flags are off).
Record 'checklist_diagnostics-log-write: not-run (standard build cannot produce it)'

# Re-record locations now that the maintainer has exercised config, LUTs and the study index.
Report-Locations 'post_'

# Close the app, then compare the install dir to the snapshot taken right after install.
Get-PackagedProcess | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
$installAfter = Get-DirSnapshot $pkg.InstallLocation
$unchanged = (($installBefore -join "`n") -ceq ($installAfter -join "`n"))
Record "install_dir_unchanged: $unchanged"

# ---- 7. Optional uninstall ------------------------------------------------------------------
$ans = (Read-Host 'Uninstall the package now and check for leftover data? y/n').Trim().ToLower()
if ($ans -eq 'y') {
  $removeThrew = $false
  try { Remove-AppxPackage -Package $pkg.PackageFullName -ErrorAction Stop } catch { $removeThrew = $true }
  Record "uninstall_remove_threw: $removeThrew"
  Record "uninstall_removed: $(-not [bool](Get-AppxPackage -Name 'DICOMViewerV3*'))"
  $leftover = (Test-Path (Join-Path $cache 'Roaming\DICOMViewerV3')) -or (Test-Path (Join-Path $cache 'Local\DICOMViewerV3'))
  Record "uninstall_leftover_redirect: $leftover"
  $ans = (Read-Host 'Remove the trusted prototype certificate from TrustedPeople? y/n').Trim().ToLower()
  if ($ans -eq 'y') {
    $thumb = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($cer)).Thumbprint
    Remove-Item "Cert:\LocalMachine\TrustedPeople\$thumb" -Force -ErrorAction SilentlyContinue
    Record "certificate_removed: $(-not (Test-Path "Cert:\LocalMachine\TrustedPeople\$thumb"))"
  }
}
Write-Output "Results written to: $resultsFile"
