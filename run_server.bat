@echo off
cd /d "%~dp0"
echo Launching isolated OmniVoice API Bridge...
python_embed\python.exe bridge\server.py
pause