# Bubs app installer for Windows (PowerShell 5.1 or 7). Installs the app into its own Python virtual
# environment under %LOCALAPPDATA%\bubs-app and adds a `bubs-app` command to your user PATH.
# Your data (%USERPROFILE%\.bubs) is never touched; uninstalling leaves it too.
#
#   irm https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.ps1 | iex
#   .\install.ps1 [-Version 2.0.0b3] [-From bubs-app-2.0.0b3.zip] [-NoWeb] [-Keyring] [-Uninstall]
#
# Installs the newest published GitHub release (or the release of -Version), never unreleased work.
# Every download is checked against its published SHA-256 before anything is installed.
# Testers only: -Main installs the newest (or -Version) zip on the main branch instead.
param(
  [string]$Version = "",
  [string]$From = "",
  [switch]$Main,
  [switch]$NoWeb,
  [switch]$Keyring,
  [switch]$Uninstall
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Repo = "rachitjha20/bubs"
$RepoRaw = "https://raw.githubusercontent.com/$Repo/main"
$Dist = "https://github.com/$Repo/raw/main/dist"
$Api = "https://api.github.com/repos/$Repo/releases?per_page=30"
$ReleaseDl = "https://github.com/$Repo/releases/download"
$Base = if ($env:BUBS_APP_DIR) { $env:BUBS_APP_DIR } else { Join-Path $env:LOCALAPPDATA "bubs-app" }
$Bin = Join-Path $Base "bin"

function Fail($msg) { Write-Host "bubs installer: $msg" -ForegroundColor Red; exit 1 }

function Add-ToUserPath($dir) {
  $cur = [Environment]::GetEnvironmentVariable("Path", "User")
  $parts = @(); if ($cur) { $parts = $cur.Split(";") | Where-Object { $_ } }
  if ($parts -notcontains $dir) {
    [Environment]::SetEnvironmentVariable("Path", (($parts + $dir) -join ";"), "User")
    return $true
  }
  return $false
}

function Remove-FromUserPath($dir) {
  $cur = [Environment]::GetEnvironmentVariable("Path", "User")
  if (-not $cur) { return }
  $parts = $cur.Split(";") | Where-Object { $_ -and $_ -ne $dir }
  [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

if ($Uninstall) {
  $exe = Join-Path $Base "venv\Scripts\bubs-app.exe"
  if (Test-Path $exe) { & $exe service uninstall *> $null }
  Remove-FromUserPath $Bin
  if (Test-Path $Base) { Remove-Item -Recurse -Force $Base }
  Write-Host "Removed the Bubs app from $Base. Your data in $env:USERPROFILE\.bubs is still there; delete it yourself if you want it gone."
  exit 0
}

# ---- Python 3.10 or newer (the py launcher first, then python on PATH)
$Py = $null
foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
  $cmd = Get-Command $cand[0] -ErrorAction SilentlyContinue
  if (-not $cmd) { continue }
  $args0 = @(); if ($cand.Count -gt 1) { $args0 = $cand[1..($cand.Count - 1)] }
  try {
    & $cmd.Source @args0 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) {
      $Py = (& $cmd.Source @args0 -c "import sys; print(sys.executable)").Trim(); break
    }
  } catch { }
}
if (-not $Py) { Fail "needs Python 3.10 or newer. Install it from python.org (tick 'Add python.exe to PATH') or: winget install Python.Python.3.13. Then run this again." }

$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("bubs-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $Tmp | Out-Null
try {
  if ($From) {
    if (-not (Test-Path $From)) { Fail "no such file: $From" }
    $Zip = (Resolve-Path $From).Path
    if ((Split-Path $Zip -Leaf) -notmatch '^bubs-app-(.+)\.zip$') { Fail "expected a file named bubs-app-<version>.zip" }
    $Version = $Matches[1]
    $SumFile = "$Zip.sha256"
    if (-not (Test-Path $SumFile)) { Fail "no $SumFile next to it; download the .sha256 file too" }
  } else {
    if ($Main) {
      if (-not $Version) {
        try { $init = (Invoke-WebRequest -UseBasicParsing "$RepoRaw/bubs-app/bubs_core/__init__.py").Content }
        catch { Fail "couldn't reach GitHub to find the version on main" }
        if ($init -match '__version__ = "([^"]+)"') { $Version = $Matches[1] } else { Fail "couldn't read the version on main" }
      }
      Write-Host "Note: -Main installs work that may not be released or fully tested yet."
      $Url = "$Dist/bubs-app-$Version.zip"
    } else {
      # The newest published release that ships bubs-app-<version>.zip and its .sha256 (or the one for -Version).
      try { $rels = Invoke-RestMethod -UseBasicParsing -Uri $Api -Headers @{ "User-Agent" = "bubs-installer"; "Accept" = "application/vnd.github+json" } }
      catch { Fail "couldn't reach GitHub to find the latest release (try again in a minute, or download the zip and use -From)" }
      $pre = @{ "a" = 0; "b" = 1; "rc" = 2; "" = 3 }
      $best = $null; $bestKey = ""
      foreach ($r in @($rels)) {
        if ($r.draft -or -not $r.tag_name) { continue }
        $names = @($r.assets | ForEach-Object { $_.name })
        foreach ($n in $names) {
          if ($n -notmatch '^bubs-app-((\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?)\.zip$') { continue }
          $m = $Matches
          if ($names -notcontains "$n.sha256") { continue }
          if ($Version -and $m[1] -ne $Version) { continue }
          $num = if ($m[6]) { [int]$m[6] } else { 0 }
          $key = "{0:D6}.{1:D6}.{2:D6}.{3}.{4:D6}" -f [int]$m[2], [int]$m[3], [int]$m[4], $pre["$($m[5])"], $num
          if (-not $best -or $key -gt $bestKey) { $best = @{ Version = $m[1]; Tag = $r.tag_name }; $bestKey = $key }
        }
      }
      if (-not $best) {
        if ($Version) { Fail "Bubs app $Version isn't a published release. See https://github.com/$Repo/releases" }
        Fail "found no published release with the Bubs app. See https://github.com/$Repo/releases"
      }
      $Version = $best.Version
      $Url = "$ReleaseDl/$($best.Tag)/bubs-app-$Version.zip"
    }
    $Zip = Join-Path $Tmp "bubs-app-$Version.zip"
    $SumFile = "$Zip.sha256"
    Write-Host "Downloading Bubs app $Version..."
    try {
      Invoke-WebRequest -UseBasicParsing $Url -OutFile $Zip
      Invoke-WebRequest -UseBasicParsing "$Url.sha256" -OutFile $SumFile
    } catch { Fail "couldn't download bubs-app-$Version.zip or its checksum" }
  }
  $Want = ((Get-Content $SumFile -Raw).Trim() -split '\s+')[0].ToLower()
  $Got = (Get-FileHash -Algorithm SHA256 $Zip).Hash.ToLower()
  if (-not $Want -or $Want -ne $Got) { Fail "the zip doesn't match its checksum (expected $Want, got $Got). Nothing was installed." }
  Write-Host ("Checked the download (SHA-256 " + $Got.Substring(0, 16) + "...).")

  New-Item -ItemType Directory -Force -Path $Base, $Bin | Out-Null
  $VPy = Join-Path $Base "venv\Scripts\python.exe"
  if (-not (Test-Path $VPy)) {
    & $Py -m venv (Join-Path $Base "venv")
    if ($LASTEXITCODE -ne 0) { Fail "couldn't make a virtual environment with $Py" }
  }
  $Extras = @(); if (-not $NoWeb) { $Extras += "web" }; if ($Keyring) { $Extras += "keyring" }
  $ExtraText = $Extras -join ","
  $Target = $Zip; if ($ExtraText) { $Target = "$Zip[$ExtraText]" }
  Write-Host "Installing (this takes a minute the first time)..."
  & $VPy -m pip install --disable-pip-version-check -q --upgrade $Target
  if ($LASTEXITCODE -ne 0) { Fail "pip couldn't install it; see the messages above. Nothing outside $Base was changed." }
  $marker = @{ version = $Version; extras = $ExtraText; installed_at = (Get-Date).ToUniversalTime().ToString("s") + "Z"; by = "install.ps1" }
  $marker | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $Base "installer.json")

  $Exe = Join-Path $Base "venv\Scripts\bubs-app.exe"
  Set-Content -Encoding ASCII (Join-Path $Bin "bubs-app.cmd") "@echo off`r`n`"$Exe`" %*"
  $added = Add-ToUserPath $Bin
  $installed = (& $Exe --version).Trim()
  if ($installed -ne $Version) { Fail "installed, but bubs-app --version said '$installed' instead of $Version" }
} finally {
  Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "Bubs app $Version is installed: $Bin\bubs-app.cmd"
if ($added) { Write-Host "Added $Bin to your user PATH. Open a new terminal to type bubs-app anywhere." }
Write-Host ""
Write-Host "Next:"
Write-Host "  bubs-app setup            pick a provider (it names the key to set)"
Write-Host "  bubs-app doctor           checks the key and model without using tokens"
Write-Host "  bubs-app serve            the web app on http://127.0.0.1:8765/"
Write-Host "  bubs-app service install  keep it running in the background, started at logon"
Write-Host "  bubs-app upgrade          later, to move to a newer version"
