@echo off
rem Build the Vulkan backend from a short root path: MSVC FileTracker
rem fails with FTK1011 on the deeply nested build-vulkan subfolders.
set "VULKAN_SDK=C:\VulkanSDK\1.4.363.1"
set "PATH=%VULKAN_SDK%\Bin;%PATH%"
set "BUILD_DIR=C:\ovb-build-vulkan"
cd /d "%~dp0omnivoice.cpp"
cmake -S . -B "%BUILD_DIR%" -DGGML_VULKAN=ON -DGGML_CUDA=OFF
if errorlevel 1 exit /b 1
cmake --build "%BUILD_DIR%" --config Release -j %NUMBER_OF_PROCESSORS%
if errorlevel 1 exit /b 1
if not exist build-vulkan mkdir build-vulkan
robocopy "%BUILD_DIR%\Release" build-vulkan\Release /E /NFL /NDL /NJH /NJS
if errorlevel 8 exit /b 1
echo Outputs copied to build-vulkan\Release
