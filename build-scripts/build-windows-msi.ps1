# Builds a Windows Installer (MSI) package from the frozen folder build\CodeBeagle.
# Requires WiX Toolset v7:  dotnet tool install --global wix --version 7.*
# WiX 7 also needs a one-time EULA acceptance:  wix eula accept wix7
# Run build-windows-freeze.ps1 (or build-windows.ps1) first.

# Resolve repository root and run from there so relative paths keep working.
Set-Location (Join-Path $PSScriptRoot '..')

if (-not (Test-Path "build\CodeBeagle")) {
    throw "build\CodeBeagle not found. Run build-windows-freeze.ps1 first."
}
if (-not (Get-Command wix -ErrorAction SilentlyContinue)) {
    throw "WiX not found. Install with: dotnet tool install --global wix --version 7.*"
}

$version    = (Get-Content VERSION | ConvertFrom-Json).local
$msiVersion = "$version.0"
$msi        = "build\CodeBeagle.Windows.$version.msi"
$srcRoot    = (Resolve-Path "build\CodeBeagle").Path
$iconPath   = (Resolve-Path "resources.src\CodeBeagle.ico").Path

if (Test-Path $msi) { Remove-Item $msi -Force }

wix build `
    -arch x64 `
    -d "Version=$msiVersion" `
    -d "SrcRoot=$srcRoot" `
    -d "IconPath=$iconPath" `
    -o $msi `
    "build-scripts\CodeBeagle.wxs"

if ($LASTEXITCODE -ne 0) {
    if ($LASTEXITCODE -eq 1) {
        Write-Host "Hint: WiX 7 requires a one-time EULA acceptance: wix eula accept wix7"
    }
    throw "wix build failed with exit code $LASTEXITCODE"
}
echo "Created $msi"
