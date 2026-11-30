# Packages self-contained OmniVoiceBridge zips: one per built backend.
# Shipped layout (what the user sees after extracting):
#   OmniVoiceBridge_<BACKEND>/
#   ├── install.bat  README.md  run_server.bat     <- entry points at the root
#   ├── models/                                    <- filled by install.bat
#   ├── omnivoice.cpp/build/Release/               <- engine binaries + DLLs
#   ├── python_embed/                              <- Python runtime
#   └── bridge/                                    <- server.py, test_api.bat, LICENSE
# Usage:  .\package.ps1              (default version 1.0.0)
#         .\package.ps1 -Version 1.2.0
param(
    [string]$Version = "1.0.0"
)

$ErrorActionPreference = "Stop"
$root     = $PSScriptRoot                                   # OmniVoice\
$cpp      = Join-Path $root "omnivoice.cpp"
$release  = Join-Path $root "release"
$cudaBin  = "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.1\bin"

# Core runtime files every backend build produces
$coreBins  = @("omnivoice-tts.exe", "ggml.dll", "ggml-base.dll", "ggml-cpu.dll")

$backends = @(
    @{ Name = "CUDA";   BuildDir = "build";        BackendDll = "ggml-cuda.dll";
        ExtraDlls = @("cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll") },
    @{ Name = "Vulkan"; BuildDir = "build-vulkan"; BackendDll = "ggml-vulkan.dll";
        ExtraDlls = @() },
    @{ Name = "CPU";    BuildDir = "build-cpu";    BackendDll = $null;
        ExtraDlls = @() }
)

if (-not (Test-Path $release)) { New-Item -ItemType Directory -Path $release | Out-Null }

foreach ($b in $backends) {
    $binDir = Join-Path $cpp (Join-Path $b.BuildDir "Release")
    if (-not (Test-Path (Join-Path $binDir "omnivoice-tts.exe"))) {
        Write-Host "SKIP  OmniVoiceBridge_$($b.Name): no build in $binDir" -ForegroundColor Yellow
        continue
    }

    $dest = Join-Path $release "OmniVoiceBridge_$($b.Name)"
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }

    # 1. Root entry points
    New-Item -ItemType Directory -Path $dest | Out-Null
    foreach ($f in @("install.bat", "run_server.bat")) { Copy-Item (Join-Path $root $f) $dest }
    if (Test-Path (Join-Path $root "README.md")) { Copy-Item (Join-Path $root "README.md") $dest }

    # 2. Bridge payload: server.py + diagnostics + upstream license
    $bridge = Join-Path $dest "bridge"
    New-Item -ItemType Directory -Path $bridge | Out-Null
    foreach ($f in @("server.py", "test_api.bat")) { Copy-Item (Join-Path $root $f) $bridge }
    if (Test-Path (Join-Path $cpp "LICENSE")) { Copy-Item (Join-Path $cpp "LICENSE") $bridge }

    # 3. Engine tree, mirroring the repo: omnivoice.cpp\build\Release
    $relDir = Join-Path $dest "omnivoice.cpp\build\Release"
    New-Item -ItemType Directory -Path $relDir | Out-Null
    foreach ($f in $coreBins) { Copy-Item (Join-Path $binDir $f) $relDir }
    if ($b.BackendDll) { Copy-Item (Join-Path $binDir $b.BackendDll) $relDir }

    # 4. Backend-specific runtime DLLs (CUDA toolkit redistributables)
    foreach ($dll in $b.ExtraDlls) {
        $srcDll = Join-Path $cudaBin $dll
        if (Test-Path $srcDll) { Copy-Item $srcDll $relDir }
        else { Write-Host "WARN  missing runtime DLL: $srcDll" -ForegroundColor Red }
    }

    # 5. VC++ runtime (freely redistributable; most systems have these already)
    foreach ($dll in @("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")) {
        $sys = Join-Path "$env:SystemRoot\System32" $dll
        if (Test-Path $sys) { Copy-Item $sys $relDir }
    }

    # 6. Embedded Python runtime (strip caches)
    $pyDest = Join-Path $dest "python_embed"
    Copy-Item -Recurse (Join-Path $root "python_embed") $pyDest
    Get-ChildItem $pyDest -Recurse -Directory -Filter "__pycache__" |
        Remove-Item -Recurse -Force
    Get-ChildItem $pyDest -Recurse -File -Filter "*.pyc" |
        Remove-Item -Force

    # 7. Empty models folder so the layout is visible before install.bat runs
    New-Item -ItemType Directory -Path (Join-Path $dest "models") | Out-Null

    # 8. Zip (folder goes inside the zip)
    $zip = Join-Path $release "OmniVoiceBridge_$($b.Name)_v$Version.zip"
    if (Test-Path $zip) { Remove-Item -Force $zip }
    $parent = (Get-Item $dest).Parent.FullName
    $folder = (Get-Item $dest).Name
    if (Get-Command tar.exe -ErrorAction SilentlyContinue) {
        tar.exe -a -c -f $zip -C $parent $folder
    } else {
        Compress-Archive -Path $dest -DestinationPath $zip
    }
    $size = "{0:N0}" -f ((Get-Item $zip).Length / 1MB)
    Write-Host "OK    $zip ($size MB)" -ForegroundColor Green
}
