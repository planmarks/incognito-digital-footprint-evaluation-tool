# The part of the Windows installer that works without a window: a Python of Incognito's own, then system\windows.py.
# system\setup.ps1 starts it, with administrator rights, and shows what it writes. Your answers come in INCOGNITO_ANSWERS.
param([ValidateSet('install', 'uninstall')][string]$What = 'install', [ValidatePattern('^S-1-[\d-]+$')][string]$Person)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # its progress bar makes downloads very slow
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$answers = $env:INCOGNITO_ANSWERS
Remove-Item Env:INCOGNITO_ANSWERS -ErrorAction SilentlyContinue  # only system\windows.py gets them

$code = 1
try {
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
    Write-Output '1. Getting Python'
    # exactly this version of uv, from its own project page. It brings Python and installs the parts
    $zip = Join-Path $work 'uv.zip'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try { Invoke-WebRequest -UseBasicParsing 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip } catch { throw 'The first part could not be downloaded. Is there an internet connection?' }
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
  $env:INCOGNITO_ANSWERS = $answers
  & $python.FullName -I -u -X utf8 (Join-Path $source 'system\windows.py') $What $Person
  $code = $LASTEXITCODE
} catch {
  Write-Output "It did not work: $($_.Exception.Message)"
} finally {
  if ($work -and (Test-Path $work)) { Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue }
}
exit $code
