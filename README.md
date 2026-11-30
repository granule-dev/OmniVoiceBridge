# OmniVoice Bridge

A small local HTTP server that turns text into speech with voice cloning
or voice design, for use with local AI setups (built for the
[MixedSignals](https://github.com/) VAM plugin, but usable from any HTTP
client).

It wraps [omnivoice.cpp](https://github.com/ServeurpersoCom/omnivoice.cpp)
(ServeurpersoCom, MIT license - see `bridge/LICENSE`) with a tiny FastAPI
service and a one-click launcher. Models run fully offline on your own machine.

- Voice cloning from a `.wav` + matching transcript `.txt`
- Voice design from attribute keywords (`female, moderate pitch, british accent`)
- HTTP endpoint: `POST http://127.0.0.1:8000/tts`

## Requirements

- Windows 10 or newer (x64)
- Pick the download matching your hardware:
  - **CUDA**: NVIDIA GPU (runtime DLLs included, no toolkit needed)
  - **Vulkan**: any NVIDIA / AMD / Intel GPU with normal drivers
  - **CPU**: anything, but noticeably slower
- ~1 GB disk for the models
- VC++ runtime DLLs are included; no other installs needed

## Setup

1. Extract the zip anywhere. The layout:

   ```
   OmniVoiceBridge_CUDA/
   ├── install.bat        <- run this first
   ├── README.md
   ├── run_server.bat     <- run this to start
   ├── models/            <- model files land here (install.bat)
   ├── omnivoice.cpp/     <- engine binaries (build\Release)
   ├── python_embed/      <- bundled Python runtime
   └── bridge/            <- server.py, test_api.bat, LICENSE
   ```

2. Run `install.bat` once - it downloads the two OmniVoice GGUF models
   (~940 MB) from HuggingFace into `models\`.
3. Run `run_server.bat`. The startup check should show all lines `[OK]`.
4. Run `bridge\test_api.bat` - it produces `api_test_speech.wav` using
   voice design, so it works before configuring any voices.

The server binds to `127.0.0.1:8000` only (nothing is exposed to your
network).

## Voices (cloning)

The server looks for clone voices - a `.wav` plus a matching `.txt`
transcript with the same base name - in a **voices folder** you choose:

- Write the folder path (one line) into `bridge\voices_path.txt`,
  next to `server.py`. Any existing folder works - for example the
  voices folder you already use with KoboldCpp:

  ```
  C:\SomeFolder\MyVoices
  ```

- If `bridge\voices_path.txt` doesn't exist, a `bridge\voices\` folder
  is used instead.

Drop files in or take them out any time - the folder is read per request,
no restart needed.

## API

`POST http://127.0.0.1:8000/tts` with JSON:

```json
{
  "text": "Hello there.",
  "voice": "natasha3.wav",
  "speed": 1.0
}
```

Response: `audio/wav`.

| Field | Meaning |
|---|---|
| `text` | text to speak (required) |
| `voice` | file name of a clone voice in the voices folder |
| `ref_wav` / `ref_text` | absolute paths - overrides the voices folder |
| `use_wav` | enable cloning (default true) |
| `use_instruct` + `instruct` | voice design attributes, comma separated: gender (`male`/`female`), age (`young adult`...), pitch (`very low pitch`...`very high pitch`), style (`whisper`), accent (`american accent`, `british accent`, ...) |
| `speed` | 1.0 = natural pace |

Voice resolution order: explicit `ref_wav` paths, then `voice` name in the
voices folder, then the first `.wav`/`.txt` pair found there.

## Using with MixedSignals (VAM)

1. Start the bridge (`run_server.bat`).
2. In the plugin's TTS settings set the backend to **OmniVoice** (URL
   defaults to `http://127.0.0.1:8000/tts`).
3. Per character, pick a voice by file name and choose clone and/or voice
   design mode. The plugin sends voice names; the server resolves them
   against its voices folder, so VAM never needs access to the files.

## Troubleshooting

- Startup check shows `MISSING` - run `install.bat`, and make sure the
  engine binaries (`omnivoice-tts.exe`, `ggml-*.dll`) are in
  `omnivoice.cpp\build\Release\`.
- `Voices folder not found` - create the folder or fix the path in
  `bridge\voices_path.txt`.
- Port 8000 already in use - another bridge instance is running; close it
  first.
- CUDA zip fails to start - update your NVIDIA driver (12.1-era runtime
  needs a driver from 2023 or later).

## Building from source

Binaries were built from
[ServeurpersoCom/omnivoice.cpp](https://github.com/ServeurpersoCom/omnivoice.cpp)
at commit `11c6719` (MSVC, CUDA 12.1). To build it yourself:

```
git clone --recurse-submodules https://github.com/ServeurpersoCom/omnivoice.cpp.git
cd omnivoice.cpp
cmake -B build-vulkan -DGGML_VULKAN=ON   # Vulkan SDK required
cmake --build build-vulkan --config Release
cmake -B build-cpu -DGGML_CUDA=OFF -DGGML_VULKAN=OFF
cmake --build build-cpu --config Release
```

Pre-converted models: <https://huggingface.co/Serveurperso/OmniVoice-GGUF>
(CC-BY-NC-4.0 - **non-commercial use only**). Drop them in `models\` at
the install root or let `install.bat` fetch them.

## Credits

- [omnivoice.cpp](https://github.com/ServeurpersoCom/omnivoice.cpp) -
  ServeurpersoCom (MIT)
- [OmniVoice](https://github.com/k2-fsa/OmniVoice) - k2-fsa (original model)
- OmniVoice-GGUF models - Serveurperso on Hugging Face (CC-BY-NC-4.0)

Bridge code license: MIT - see `LICENSE` (root). Engine license:
MIT - see `bridge/LICENSE`.
