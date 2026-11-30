@echo off
cd /d "%~dp0"
echo Sending test speech prompt to local OmniVoice API endpoint...
echo Uses voice design, so this works before configuring a voices folder.
echo.

curl.exe -X POST "http://127.0.0.1:8000/tts" ^
  -H "Content-Type: application/json" ^
  -d "{\"text\": \"G'day mate. This is a live test message sent straight through the local web server endpoint, and it sounds like it goes completely alright [laughter].\", \"use_wav\": false, \"use_instruct\": true, \"instruct\": \"female, moderate pitch\"}" ^
  --output "api_test_speech.wav"

echo.
echo.
echo Check completed! Look for 'api_test_speech.wav' in your folder.
pause
