# Portable Windows build: a ZIP holding one PyInstaller one-folder build per entry point
# (WP-PKG-01, #169).
#
# UNRUN. PyInstaller's licence is an open owner decision, see docs/spikes/pkg-build-tool-licences.md.
# The script installs nothing: it expects a Python that already has ectt[gui] and PyInstaller.
# Option names were read from the PyInstaller v6.22.3 source.
param(
    [string]$Python = '.venv\Scripts\python.exe',
    [string]$OutDir = 'dist'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root

function Invoke-Python {
    & $Python @args
    if ($LASTEXITCODE -ne 0) { throw "python $($args -join ' ') failed with exit code $LASTEXITCODE" }
}

Invoke-Python -c 'import PyInstaller, PySide6, ectt'
$version = Invoke-Python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"

$name = "ectt-$version"
$stage = Join-Path $root "build\release\$name"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }

$entries = @(
    @{ Name = 'ectt'; Script = 'src\ectt\cli\__main__.py'; Window = '--console' },
    @{ Name = 'ectt-gui'; Script = 'src\ectt\gui\__main__.py'; Window = '--windowed' }
)
foreach ($entry in $entries) {
    Invoke-Python -m PyInstaller $entry.Script --onedir --noconfirm --clean $entry.Window `
        --name $entry.Name --distpath $stage --workpath 'build\release\work' `
        --specpath 'build\release' --paths (Join-Path $root 'src') `
        --collect-submodules ectt --collect-data ectt --collect-binaries clang `
        --copy-metadata ectt --copy-metadata libclang --copy-metadata PyYAML
}
Copy-Item LICENSE $stage

New-Item -ItemType Directory -Force $OutDir | Out-Null
$zip = Join-Path $OutDir "$name-win64.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path $stage -DestinationPath $zip
Write-Output $zip
