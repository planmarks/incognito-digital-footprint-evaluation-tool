# The first part of the Windows installer: administrator rights and a Python of Incognito's own. system\windows.py does the rest.
param([ValidateSet('install', 'uninstall')][string]$What = 'install', [ValidatePattern('^(S-1-[\d-]+)?$')][string]$Person = '')
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # its progress bar makes downloads very slow
$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $Person) { $Person = $me.User.Value }  # who installs it: an administrator may type their password for somebody else

if (-not ([Security.Principal.WindowsPrincipal]$me).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  try {
    Start-Process -Verb RunAs -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" $What $Person"
    Write-Host 'The installer goes on in the new window.'
    exit 0
  } catch {
    Write-Host 'Incognito needs administrator rights once, to set up its services and their walls. Nothing was changed.'
    exit 1
  }
}

$code = 1
try {
  $host.UI.RawUI.WindowTitle = 'Incognito'
  if (-not [Environment]::Is64BitOperatingSystem -or [Environment]::OSVersion.Version.Build -lt 17763) { throw 'Incognito needs a 64-bit Windows 10 (version 1809 or newer) or Windows 11.' }
  $D = Join-Path $env:ProgramFiles 'Incognito'
  $source = Split-Path $PSScriptRoot
  $work = Join-Path $env:SystemRoot ('Temp\incognito-' + [Guid]::NewGuid().ToString('N'))  # only administrators can change what is in it
  $null = New-Item -ItemType Directory $work
  & "$env:SystemRoot\System32\icacls.exe" $work /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
  Get-ChildItem Env:UV_*, Env:PIP_*, Env:PYTHON* -ErrorAction SilentlyContinue | Remove-Item  # settings of your own would change where the parts come from
  $env:TEMP = $env:TMP = $work
  $env:UV_LINK_MODE = 'copy'  # links would keep the closed rights of the work folder
  $env:UV_PYTHON_INSTALL_DIR = Join-Path $D 'python'
  $env:UV_CACHE_DIR = Join-Path $work 'cache'
  $env:UV_NO_CONFIG = '1'
  $env:UV_PYTHON_INSTALL_REGISTRY = '0'

  if ($What -eq 'install') {
    Write-Host '1. Getting Python'
    # exactly this version of uv, from its own project page. It brings Python and installs the parts
    $zip = Join-Path $work 'uv.zip'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f') { throw 'The download of uv is not the expected file. Try again later.' }
    Expand-Archive $zip (Join-Path $work 'uv')
    $uv = (Get-ChildItem (Join-Path $work 'uv') -Recurse -Filter uv.exe | Select-Object -First 1).FullName
    & $uv python install --quiet --no-bin 3.12
    if ($LASTEXITCODE) { throw 'Python could not be downloaded. Is there an internet connection?' }
    $env:INCOGNITO_UV = $uv
  }
  $python = Get-ChildItem (Join-Path $D 'python\cpython-3.12.*-windows-*\python.exe') -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
  if (-not $python) { throw 'Incognito is not installed on this computer.' }
  if ($What -eq 'uninstall') {  # a copy: the program cannot delete the Python it runs with
    Copy-Item $python.Directory.FullName (Join-Path $work 'python') -Recurse
    $python = Get-Item (Join-Path $work 'python\python.exe')
  }
  & $python.FullName -I -X utf8 (Join-Path $source 'system\windows.py') $What $Person
  $code = $LASTEXITCODE
} catch {
  Write-Host "`nIt did not work: $($_.Exception.Message)" -ForegroundColor Red
} finally {
  if ($work -and (Test-Path $work)) { Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue }
}
Write-Host ''
$null = Read-Host 'Press Enter to close this window'
exit $code
