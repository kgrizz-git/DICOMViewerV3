<#
.SYNOPSIS
  Adds resources.pri to a staged MSIX folder so that Windows finds the icon variants.

.DESCRIPTION
  Windows picks an icon's size, theme and "unplated" variant through resources.pri, not by
  file name. Without that file it uses the plain 44 px logo on a coloured plate.

  Only the assets folder is indexed. MakePri reads folder and file names as qualifiers, and
  the app's own folders hold thousands of files that are not package resources.

  Used by the msix_prototype job in .github/workflows/build.yml.

.PARAMETER Stage
  Folder that scripts/build_msix_manifest.py wrote (holds AppxManifest.xml and assets).

.PARAMETER MakePri
  Full path of makepri.exe from the Windows SDK.
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string]$Stage,
  [Parameter(Mandatory = $true)][string]$MakePri
)

$ErrorActionPreference = 'Stop'

$stagePath = (Resolve-Path $Stage).Path
$manifest = Join-Path $stagePath 'AppxManifest.xml'
$assets = Join-Path $stagePath 'assets'
foreach ($p in @($manifest, $assets)) {
  if (-not (Test-Path $p)) { throw "Missing from the staged package: $p" }
}

$work = Join-Path ([System.IO.Path]::GetTempPath()) ("msix-pri-" + [guid]::NewGuid())
$root = Join-Path $work 'root'
New-Item -ItemType Directory -Force -Path $root | Out-Null
try {
  Copy-Item $assets -Destination (Join-Path $root 'assets') -Recurse
  $config = Join-Path $work 'priconfig.xml'
  & $MakePri createconfig /cf $config /dq en-US /o
  if ($LASTEXITCODE -ne 0) { throw 'makepri createconfig failed' }

  # The default config splits scales into separate resource packages. This is one package.
  [xml]$xml = Get-Content $config -Raw
  $packaging = $xml.SelectSingleNode('/resources/packaging')
  if ($packaging) {
    $xml.DocumentElement.RemoveChild($packaging) | Out-Null
    $xml.Save($config)
  }

  & $MakePri new /pr $root /cf $config /mn $manifest /of (Join-Path $stagePath 'resources.pri') /o
  if ($LASTEXITCODE -ne 0) { throw 'makepri new failed' }

  # Confirm that the unplated icons are in the index before anything is packed.
  $dump = Join-Path $work 'dump.xml'
  & $MakePri dump /if (Join-Path $stagePath 'resources.pri') /of $dump /o
  if ($LASTEXITCODE -ne 0) { throw 'makepri dump failed' }
  if (-not (Select-String -Path $dump -Pattern 'altform-unplated' -SimpleMatch -Quiet)) {
    throw 'resources.pri does not list the unplated icons'
  }
  Write-Output 'resources.pri written, unplated icons indexed'
}
finally {
  Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
}
