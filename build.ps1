[CmdletBinding()]
param(
    [switch] $Installer,
    [string] $IsccPath
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required for this build.' }
if ($IsccPath) { $IsccPath = (Resolve-Path -LiteralPath $IsccPath).ProviderPath }

Push-Location -LiteralPath $PSScriptRoot
try {
    # PyInstaller replaces its own output directory on rebuild.
    $outputPaths = @('build', 'build\AgentBridge', 'dist', 'dist\AgentBridge', 'dist\AgentBridge-Setup-x64.exe')
    foreach ($relativePath in $outputPaths) {
        $outputPath = Join-Path $PSScriptRoot $relativePath
        $outputItem = Get-Item -LiteralPath $outputPath -Force -ErrorAction SilentlyContinue
        if ($null -ne $outputItem -and ($outputItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Build output must not be a link: $outputPath"
        }
    }

    uv run --locked --python 3.12 --group build python -m PyInstaller --noconfirm --workpath build --distpath dist packaging/AgentBridge.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit $LASTEXITCODE)." }

    if ($Installer -or $IsccPath) {
        if (-not $IsccPath) {
            $compiler = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue
            if ($compiler) { $IsccPath = $compiler.Source }
        }
        if (-not $IsccPath -or -not (Test-Path -LiteralPath $IsccPath -PathType Leaf)) {
            throw 'Supply the Inno Setup compiler with -IsccPath <path to ISCC.exe>.'
        }
        & $IsccPath '-q' 'packaging\AgentBridge.iss'
        if ($LASTEXITCODE -ne 0) { throw "ISCC failed (exit $LASTEXITCODE)." }
        Get-Item -LiteralPath 'dist\AgentBridge-Setup-x64.exe' | Select-Object FullName, Length
    }
}
finally {
    Pop-Location
}
