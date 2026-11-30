@echo off
cd /d "%~dp0omnivoice.cpp"
cmake -B build-cpu -DGGML_CUDA=OFF -DGGML_VULKAN=OFF
if errorlevel 1 exit /b 1
cmake --build build-cpu --config Release -j %NUMBER_OF_PROCESSORS%
