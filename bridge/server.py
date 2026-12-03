import subprocess
import os
import io
import re
import time
import struct
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="OmniVoice Bridge")


def wav_duration_seconds(path):
    """Return audio length in seconds from a WAV header."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        if len(raw) < 44 or raw[0:4] != b"RIFF" or raw[8:12] != b"WAVE":
            return None
        byte_rate = struct.unpack_from("<I", raw, 28)[0]
        if byte_rate == 0:
            return None
        data_size = None
        for i in range(12, len(raw) - 8):
            if raw[i:i + 4] == b"data":
                data_size = struct.unpack_from("<I", raw, i + 4)[0]
                break
        if data_size is None:
            data_size = len(raw) - 44
        return float(data_size) / float(byte_rate)
    except Exception:
        return None


# Rough natural-speaking-rate estimate used to derive a target --duration from
# the requested speed. English speech averages ~14-16 chars/sec; we blend a
# chars-based estimate with a word-based one (words ~2.5/sec) for stability.
_CHARS_PER_SEC = 14.0
_WORDS_PER_SEC = 2.6
_MIN_DURATION = 0.5

# The engine reports generation progress via "[MaskGIT-Step] n/m" lines and
# "[MaskGIT] [bar] n/m" updates; those render as one updating "Progress" line.
# All other engine output is captured for failure reporting but not logged.
_MASKGIT_PROGRESS_RE = re.compile(r"\[MaskGIT(?:-Step)?\]\s*(?:\[[#-]+\])?\s*(\d+)\s*/\s*(\d+)")
_PROGRESS_BAR_WIDTH = 20


def estimate_natural_seconds(text):
    if not text:
        return _MIN_DURATION
    stripped = text.strip()
    char_est = len(stripped) / _CHARS_PER_SEC
    word_est = (len(stripped.split()) / _WORDS_PER_SEC) if stripped else 0.0
    # Average the two heuristics so neither dominates on edge cases.
    est = (char_est + word_est) / 2.0
    return max(_MIN_DURATION, est)


def target_duration_seconds(text, speed):
    """Map a speed multiplier (1.0 = normal) to a CLI --duration in seconds.
    Higher speed => shorter audio."""
    if speed is None or speed <= 0:
        speed = 1.0
    natural = estimate_natural_seconds(text)
    return max(_MIN_DURATION, natural / speed)

# Get the absolute path of the folder this server.py file is sitting in.
# In release layouts that is the bridge\ folder, so ROOT_DIR is the install
# root where models\, omnivoice.cpp\ and python_embed\ live.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)


def find_existing(*candidates):
    """Return the first candidate path that exists, else the first candidate."""
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]


# Prefer the engine beside server.py, then the omnivoice.cpp engine tree
# (beside server.py in the repo, beside bridge\ in release layouts).
EXE_PATH = find_existing(
    os.path.join(BASE_DIR, "omnivoice-tts.exe"),
    os.path.join(BASE_DIR, "omnivoice.cpp", "build", "Release", "omnivoice-tts.exe"),
    os.path.join(ROOT_DIR, "omnivoice.cpp", "build", "Release", "omnivoice-tts.exe"),
    os.path.join(ROOT_DIR, "omnivoice-tts.exe"),
)
MODEL_PATH = find_existing(
    os.path.join(BASE_DIR, "models", "omnivoice-base-Q8_0.gguf"),
    os.path.join(BASE_DIR, "omnivoice.cpp", "models", "omnivoice-base-Q8_0.gguf"),
    os.path.join(ROOT_DIR, "models", "omnivoice-base-Q8_0.gguf"),
    os.path.join(ROOT_DIR, "omnivoice.cpp", "models", "omnivoice-base-Q8_0.gguf"),
)
CODEC_PATH = find_existing(
    os.path.join(BASE_DIR, "models", "omnivoice-tokenizer-Q8_0.gguf"),
    os.path.join(BASE_DIR, "omnivoice.cpp", "models", "omnivoice-tokenizer-Q8_0.gguf"),
    os.path.join(ROOT_DIR, "models", "omnivoice-tokenizer-Q8_0.gguf"),
    os.path.join(ROOT_DIR, "omnivoice.cpp", "models", "omnivoice-tokenizer-Q8_0.gguf"),
)

# The voices folder holds .wav + .txt clone pairs. Point it at any existing
# folder (e.g. a KoboldCpp voices folder) by writing the path into
# voices_path.txt beside this file; otherwise voices\ beside server.py is used.
VOICES_CONFIG = os.path.join(BASE_DIR, "voices_path.txt")
DEFAULT_VOICES_DIR = os.path.join(BASE_DIR, "voices")


def load_voices_dir():
    try:
        with open(VOICES_CONFIG, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line:
                    return line
    except OSError:
        pass
    return DEFAULT_VOICES_DIR


VOICES_DIR = load_voices_dir()


def first_voice_pair():
    """Return (wav, txt) for the first clone pair in the voices folder, or None."""
    try:
        for name in sorted(os.listdir(VOICES_DIR)):
            if name.lower().endswith(".wav"):
                txt = os.path.join(VOICES_DIR, os.path.splitext(name)[0] + ".txt")
                if os.path.exists(txt):
                    return os.path.join(VOICES_DIR, name), txt
    except OSError:
        pass
    return None


def startup_report():
    print("[OmniVoice] Startup check:")
    for label, path in (("engine", EXE_PATH), ("model", MODEL_PATH), ("codec", CODEC_PATH)):
        state = "OK" if os.path.exists(path) else "MISSING"
        print(f"  {label:7}: [{state}] {path}")
    pairs = len([n for n in os.listdir(VOICES_DIR) if n.lower().endswith(".wav")]) if os.path.isdir(VOICES_DIR) else 0
    print(f"  voices : {VOICES_DIR} ({pairs} .wav files)")
    if not os.path.exists(EXE_PATH) or not os.path.exists(MODEL_PATH) or not os.path.exists(CODEC_PATH):
        print("[OmniVoice] Missing files above. Run install.bat to download models;")
        print("            the engine (omnivoice-tts.exe + ggml DLLs) belongs in")
        print("            omnivoice.cpp\\build\\Release\\ at the install root.")
    if not os.path.isdir(VOICES_DIR):
        print(f"[OmniVoice] Voices folder not found. Create it, or write your existing")
        print(f"            voices folder path into: {VOICES_CONFIG}")

startup_report()

OUTPUT_FILE = os.path.join(BASE_DIR, "api_output.wav")

class SpeechRequest(BaseModel):
    text: str
    instruct: str = ""                       # voice-design attribute string
    ref_wav: str = None                      # clone reference (.wav), absolute path
    ref_text: str = None                     # clone reference transcript (.txt)
    voice: str = None                        # clone voice by name, resolved in VOICES_DIR
    speed: float = 1.0
    use_wav: bool = True                     # clone from reference wav
    use_instruct: bool = False               # voice design from instruct attrs

@app.post("/tts")
def generate_speech(request: SpeechRequest):
    ref_wav = request.ref_wav
    ref_text = request.ref_text

    # Voice resolution order:
    #   1. explicit ref_wav/ref_text paths from the caller
    #   2. a voice name looked up in the configured voices folder
    #   3. the first .wav/.txt pair found in the voices folder
    voice_error = None
    if not ref_wav and request.voice:
        name = os.path.basename(request.voice.strip())
        if not name.lower().endswith(".wav"):
            name += ".wav"
        ref_wav = os.path.join(VOICES_DIR, name)
        ref_text = os.path.join(VOICES_DIR, os.path.splitext(name)[0] + ".txt")
        if not (os.path.exists(ref_wav) and os.path.exists(ref_text)):
            voice_error = (f"Voice '{request.voice}' not found in voices folder '{VOICES_DIR}'. "
                           f"Check voices_path.txt beside server.py.")

    if not ref_wav:
        pair = first_voice_pair()
        if pair:
            ref_wav, ref_text = pair

    # Decide which generation modes are active. OmniVoice supports clone
    # (ref-wav/ref-text), voice design (instruct), or both.
    use_clone = request.use_wav and ref_wav is not None and os.path.exists(ref_wav) and os.path.exists(ref_text)
    use_design = request.use_instruct and bool(request.instruct.strip())

    print(f"[OmniVoice] Request received:")
    print(f"  text         : {request.text}")
    print(f"  use_wav      : {request.use_wav} (clone active: {use_clone})")
    print(f"  use_instruct : {request.use_instruct} (design active: {use_design})")
    print(f"  instruct     : {request.instruct}")
    print(f"  ref_wav      : {ref_wav}")
    print(f"  ref_text     : {ref_text}")
    print(f"  speed        : {request.speed}")

    if voice_error and not use_clone and not use_design:
        raise HTTPException(status_code=400, detail=voice_error)
    if not use_clone and not use_design:
        raise HTTPException(status_code=400,
            detail="No valid TTS mode: enable .wav clone (with matching ref files) or instruct voice design.")

    # Translate speed multiplier into a target output duration. The omnivoice-tts
    # CLI has no --speed flag, but --duration sets the output length, which is
    # equivalent to controlling the speaking rate.
    duration = target_duration_seconds(request.text, request.speed)
    print(f"  duration     : {duration:.2f}s (est. natural {estimate_natural_seconds(request.text):.2f}s)")

    temp_prompt_path = os.path.join(BASE_DIR, "temp_prompt.txt")
    with open(temp_prompt_path, "w", encoding="utf-8") as f:
        f.write(request.text)

    cmd = [
        EXE_PATH,
        "--model", MODEL_PATH,
        "--codec", CODEC_PATH,
        "--lang", "English",
        "--duration", f"{duration:.2f}",
        "-o", OUTPUT_FILE
    ]
    if use_clone:
        cmd += ["--ref-wav", ref_wav, "--ref-text", ref_text]
    if use_design:
        cmd += ["--instruct", request.instruct]

    try:
        start = time.time()
        # We process purely via absolute paths, eliminating directory confusion.
        # The engine's output is streamed live so generation progress shows up
        # in the server console instead of being held until the run ends.
        with open(temp_prompt_path, "r", encoding="utf-8") as infile:
            proc = subprocess.Popen(cmd, stdin=infile,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        engine_log = []
        stream = io.TextIOWrapper(proc.stdout, encoding="utf-8",
                                  errors="backslashreplace")
        in_progress = False
        for line in stream:
            text = line.strip()
            if not text:
                continue
            step_match = _MASKGIT_PROGRESS_RE.search(text)
            if step_match:
                step, total = int(step_match.group(1)), int(step_match.group(2))
                filled = int(round(_PROGRESS_BAR_WIDTH * step / float(total))) if total else _PROGRESS_BAR_WIDTH
                bar = "#" * filled + "-" * (_PROGRESS_BAR_WIDTH - filled)
                print(f"\r[OmniVoice] Progress [{bar}] {step}/{total} ",
                      end="", flush=True)
                in_progress = True
                continue
            engine_log.append(text)
        if in_progress:
            print(flush=True)
        stream.close()
        proc.wait()
        elapsed = time.time() - start
        if proc.returncode != 0:
            raise subprocess.CalledProcessError(
                proc.returncode, cmd,
                stderr="\n".join(engine_log).encode("utf-8", "backslashreplace"))
        if os.path.exists(OUTPUT_FILE):
            size_kb = os.path.getsize(OUTPUT_FILE) / 1024.0
            audio_len = wav_duration_seconds(OUTPUT_FILE)
            if audio_len and audio_len > 0:
                rt = audio_len / elapsed
                print(f"[OmniVoice] Generation complete in {elapsed:.2f}s ({size_kb:.1f} KB, "
                      f"audio {audio_len:.2f}s, {rt:.2f}x realtime) -> {OUTPUT_FILE}")
            else:
                print(f"[OmniVoice] Generation complete in {elapsed:.2f}s ({size_kb:.1f} KB) -> {OUTPUT_FILE}")
            return FileResponse(OUTPUT_FILE, media_type="audio/wav", filename="speech.wav")
        raise HTTPException(status_code=500, detail="C++ completed but audio file wasn't created.")
    except subprocess.CalledProcessError as e:
        elapsed = time.time() - start
        error_msg = e.stderr.decode('utf-8', errors='backslashreplace')
        print(f"[OmniVoice] Generation failed after {elapsed:.2f}s: {error_msg}")
        raise HTTPException(status_code=500, detail=f"C++ Engine Error: {error_msg}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
