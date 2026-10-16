<#
Windows: one command. Creates a venv from the hash lock, then hands over to the shared Python
installer core (python -m lair.installer), the same one install.sh and the container use.
  .\bootstrap\install.ps1 service --listen https://0.0.0.0:8443 --tls-cert ... --tls-key ... `
      --roster-source git+https://github.com/<owner>/quality-gates.git --roster-ref <sha> --owner-key <pub> --dry-run
  .\bootstrap\install.ps1 client --server https://lair.example:8443 --ca ca.pem --token-file $HOME\.lair-token
Every argument after the script name goes to the installer core. Paths come from the platform layer
(ProgramData, APPDATA); nothing assumes a drive letter or a workspace folder.
#>
$ErrorActionPreference = 'Stop'
$Kit = Split-Path -Parent $PSScriptRoot
$IsAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
$Prefix = if ($env:LAIR_PREFIX) { $env:LAIR_PREFIX } elseif ($IsAdmin) { Join-Path $env:ProgramFiles 'lair' } else { Join-Path $env:LOCALAPPDATA 'lair' }
$Py = if ($env:PYTHON) { $env:PYTHON } else { 'py' }
$PyArgs = if ($Py -eq 'py') { @('-3') } else { @() }
& $Py @PyArgs -c "import sys; sys.exit(sys.version_info < (3, 11))"
if ($LASTEXITCODE -ne 0) { throw 'python 3.11+ required' }
& $Py @PyArgs -m venv (Join-Path $Prefix 'venv')
$VPy = Join-Path $Prefix 'venv\Scripts\python.exe'
& $VPy -m pip install -q --require-hashes --no-deps -r (Join-Path $Kit 'bootstrap\requirements.win-amd64.lock')
if ($LASTEXITCODE -ne 0) { throw 'locked install failed' }
$Lib = Join-Path $Prefix 'lib'
New-Item -ItemType Directory -Force $Lib | Out-Null
Remove-Item -Recurse -Force (Join-Path $Lib 'lair') -ErrorAction SilentlyContinue
Copy-Item -Recurse (Join-Path $Kit 'tool\lair') (Join-Path $Lib 'lair')
$Site = & $VPy -c "import sysconfig; print(sysconfig.get_paths()['purelib'])"
Set-Content -Path (Join-Path $Site 'lair.pth') -Value $Lib -Encoding ascii
Push-Location (Join-Path $Kit 'tool')
try { & $VPy -m lair.installer @args --python $VPy; exit $LASTEXITCODE } finally { Pop-Location }
