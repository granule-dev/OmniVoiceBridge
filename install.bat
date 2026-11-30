@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo  OmniVoice Bridge - model installer
echo ============================================
echo.
echo Downloads the two OmniVoice GGUF models (~940 MB total) from
echo HuggingFace into models\ next to this script.
echo.

where curl.exe >nul 2>nul
if errorlevel 1 (
    echo ERROR: curl.exe not found. It ships with Windows 10 1803+.
    pause
    exit /b 1
)

if not exist models mkdir models

call :download "omnivoice-base-Q8_0.gguf"      || goto :fail
call :download "omnivoice-tokenizer-Q8_0.gguf" || goto :fail

echo.
echo Done. Start the bridge with run_server.bat, then test with test_api.bat.
echo To use voice clones, write your voices folder path (one line) into
echo voices_path.txt, or drop .wav/.txt pairs into the voices\ folder.
echo.
pause
exit /b 0

:download
set "NAME=%~1"
if exist "models\%NAME%" (
    echo Already present: models\%NAME%
    exit /b 0
)
echo Downloading %NAME% ...
curl.exe -L --fail --progress-bar -o "models\%NAME%.tmp" "https://huggingface.co/Serveurperso/OmniVoice-GGUF/resolve/main/%NAME%"
if errorlevel 1 (
    del "models\%NAME%.tmp" 2>nul
    echo ERROR: download failed for %NAME%
    exit /b 1
)
ren "models\%NAME%.tmp" "%NAME%"
echo Saved: models\%NAME%
exit /b 0

:fail
echo.
echo Install incomplete. Re-run install.bat to retry.
pause
exit /b 1
