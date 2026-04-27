# OIC Ear System — Audio Input Specification

## Overview

The Ear System is the audio shell of the Ocular Intelligence Core. It gives the OIC the ability to hear through a microphone, detect when you are speaking, transcribe speech to text, and route that text into the LLM Core alongside the visual stream — all locally, no cloud, no API keys.

The ear plugs directly into the same pipeline as the eye. Audio tokens and visual tokens arrive at the LLM Core together every forward pass.

---

## Architecture: The Ear Pipeline

```
Microphone
    ↓
Audio Capture (sounddevice, 16 kHz, mono, float32)
    ↓
VAD — Voice Activity Detection (WebRTC VAD, 10 ms frames)
    ↓  [silence discarded]
Speech Buffer (accumulate voiced frames)
    ↓  [on silence end → flush]
Whisper Transcription (faster-whisper, base.en)
    ↓
Text Token Stream
    ↓
LLM Core (joins visual tokens + memory tokens)
    ↓
TTS Response → Speaker
```

The only frames that reach Whisper are frames where speech is detected. All silence is discarded before transcription. This is how the system avoids running Whisper on dead air and keeps latency low.

---

## Stage 1: Audio Capture

Capture raw audio from the microphone as a continuous stream.

```python
# shell_ear_capture.py
import sounddevice as sd
import numpy as np
from collections import deque

SAMPLE_RATE   = 16000   # Hz — required by Whisper
CHANNELS      = 1       # mono
DTYPE         = "float32"
BLOCK_DURATION_MS = 10  # ms per callback block (160 samples at 16 kHz)
BLOCK_SAMPLES  = int(SAMPLE_RATE * BLOCK_DURATION_MS / 1000)  # = 160

audio_queue = deque()

def audio_callback(indata, frames, time, status):
    audio_queue.append(indata[:, 0].copy())  # [160] float32

stream = sd.InputStream(
    samplerate=SAMPLE_RATE,
    channels=CHANNELS,
    dtype=DTYPE,
    blocksize=BLOCK_SAMPLES,
    callback=audio_callback
)
```

**Key numbers:**
- Sample rate: 16,000 Hz (Whisper's native rate — resampling adds latency)
- Frame size: 160 samples = 10 ms per frame
- Memory per second of audio: 16,000 × 4 bytes = 64 KB/s
- Memory per hour of audio: ~230 MB/hr (if stored; buffer is discarded after transcription)

---

## Stage 2: Voice Activity Detection (VAD)

WebRTC VAD is a Google-developed GMM-based voice activity detector.
It runs in ~0.05 ms per 10 ms frame — negligible overhead.

```python
# shell_ear_vad.py
import webrtcvad

vad = webrtcvad.Vad(mode=2)
# mode 0 = least aggressive (catches more speech, more false positives)
# mode 1 = moderate
# mode 2 = aggressive  ← recommended
# mode 3 = very aggressive (may clip quiet speech)

FRAME_DURATION_MS = 10      # must be 10, 20, or 30 ms for WebRTC VAD
SAMPLE_RATE       = 16000
BYTES_PER_SAMPLE  = 2       # int16 format required by webrtcvad
PADDING_CHUNKS    = 10      # 100 ms of post-speech padding before flush

def is_speech(float32_frame):
    # WebRTC VAD requires int16 PCM bytes
    int16_frame = (float32_frame * 32768).astype("int16")
    return vad.is_speech(int16_frame.tobytes(), SAMPLE_RATE)
```

**Buffering strategy:**
- Voiced frames → accumulate in speech_buffer
- Silence frames → increment silence_counter
- When silence_counter > PADDING_CHUNKS (100 ms of silence after speech):
  - flush speech_buffer → send to Whisper
  - reset speech_buffer and silence_counter

This means the system sends audio to Whisper only when a sentence is complete, not mid-word.

---

## Stage 3: Whisper Transcription

### Model Comparison

| Model | Params | VRAM | WER (en) | Latency (RTF) | Latency (abs, 5s clip) |
|---|---|---|---|---|---|
| whisper-tiny.en | 39M | ~390 MB | ~5.7% | ~0.06× | ~300 ms |
| whisper-base.en | 74M | ~740 MB | ~4.2% | ~0.12× | ~600 ms |
| whisper-small.en | 244M | ~970 MB | ~3.4% | ~0.30× | ~1,500 ms |
| whisper-medium.en | 769M | ~1.5 GB | ~3.0% | ~0.80× | ~4,000 ms |
| whisper-large-v3-turbo | 809M | ~1.6 GB | ~2.7% | ~0.20× | ~1,000 ms |

RTF = Real-Time Factor (ratio of processing time to audio duration).
Lower is faster. RTF < 1.0 = faster than real time.

**Recommendation for OIC:** `whisper-base.en` for everyday conversation.
Switch to `whisper-large-v3-turbo` for technical vocabulary (quantum computing, medical terms, etc.) — it has far better word error rate on domain-specific speech.

### Implementation (faster-whisper)

`faster-whisper` runs Whisper with CTranslate2 backend — 2–4× faster than the original OpenAI implementation.

```python
# shell_ear_whisper.py
from faster_whisper import WhisperModel

model = WhisperModel(
    model_size_or_path="base.en",   # swap to "large-v3-turbo" for accuracy
    device="cuda",                  # "cpu" if no GPU available
    compute_type="float16",         # "int8" for CPU-only path
    cpu_threads=4,                  # used only when device="cpu"
    num_workers=1
)

def transcribe(speech_buffer: np.ndarray) -> str:
    # speech_buffer: float32 array, 16 kHz mono
    segments, info = model.transcribe(
        speech_buffer,
        language="en",
        beam_size=1,               # beam_size=1 for lowest latency
        vad_filter=False,          # we already did VAD ourselves
        temperature=0.0            # no sampling, deterministic
    )
    return " ".join(segment.text.strip() for segment in segments)
```

---

## Stage 4: Wake Word (Optional but Recommended)

Without a wake word, Whisper transcribes everything it hears — including background TV, other people talking, or ambient noise that makes it past VAD.

A wake word makes the OIC passive by default. It activates only when it hears its name.

### Options

| Library | Model Size | Latency | Custom Wake Word | License |
|---|---|---|---|---|
| Porcupine (Picovoice) | ~60 KB | < 1 ms | Yes (free tier) | Proprietary, free tier |
| openWakeWord | ~400 KB–3 MB | ~10 ms | Yes (train custom) | Apache 2.0 |
| precise-lite | ~100 KB | ~5 ms | Yes | Apache 2.0 |

**Recommendation:** `openWakeWord` — open source, no account required, you can train a custom wake word using your own voice in ~30 minutes.

```python
# shell_ear_wakeword.py
import openwakeword
from openwakeword.model import Model

oww_model = Model(
    wakeword_models=["hey_jarvis"],  # or your custom model path
    inference_framework="onnx"
)

def check_wake_word(audio_chunk: np.ndarray) -> bool:
    prediction = oww_model.predict(audio_chunk)
    return any(score > 0.5 for score in prediction.values())
```

With a wake word: OIC sits in passive mode, consuming ~5 mW of extra CPU.
After wake word detected: activates VAD → Whisper pipeline for one full utterance.

---

## Stage 5: Full Ear Pipeline

```python
# shell_ear.py — complete ear pipeline

import sounddevice as sd
import numpy as np
import webrtcvad
from faster_whisper import WhisperModel
from collections import deque
import threading
import queue

SAMPLE_RATE     = 16000
BLOCK_MS        = 10
BLOCK_SAMPLES   = int(SAMPLE_RATE * BLOCK_MS / 1000)  # 160
PADDING_CHUNKS  = 10   # 100 ms silence before flush
MAX_SPEECH_SEC  = 30   # hard limit per utterance

class EarShell:
    def __init__(self, on_transcript_callback):
        self.vad          = webrtcvad.Vad(mode=2)
        self.whisper      = WhisperModel("base.en", device="cuda", compute_type="float16")
        self.callback     = on_transcript_callback
        self.speech_buf   = []
        self.silence_cnt  = 0
        self.speaking     = False
        self.audio_q      = queue.Queue()

    def _is_speech(self, frame_f32):
        pcm = (frame_f32 * 32768).astype("int16").tobytes()
        return self.vad.is_speech(pcm, SAMPLE_RATE)

    def _capture_callback(self, indata, frames, time, status):
        self.audio_q.put(indata[:, 0].copy())

    def _process_loop(self):
        while True:
            frame = self.audio_q.get()
            voiced = self._is_speech(frame)

            if voiced:
                self.speaking = True
                self.silence_cnt = 0
                self.speech_buf.append(frame)
            elif self.speaking:
                self.silence_cnt += 1
                self.speech_buf.append(frame)  # include padding frames
                if self.silence_cnt >= PADDING_CHUNKS:
                    # Utterance complete — transcribe
                    audio = np.concatenate(self.speech_buf)
                    if len(audio) / SAMPLE_RATE >= 0.3:  # ignore < 300ms clips
                        text = self._transcribe(audio)
                        if text.strip():
                            self.callback(text.strip())
                    # Reset
                    self.speech_buf = []
                    self.silence_cnt = 0
                    self.speaking = False

    def _transcribe(self, audio: np.ndarray) -> str:
        segments, _ = self.whisper.transcribe(
            audio, language="en", beam_size=1, temperature=0.0
        )
        return " ".join(seg.text.strip() for seg in segments)

    def start(self):
        t = threading.Thread(target=self._process_loop, daemon=True)
        t.start()
        with sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1,
            dtype="float32", blocksize=BLOCK_SAMPLES,
            callback=self._capture_callback
        ):
            t.join()

# Usage:
# def on_transcript(text):
#     oic_llm_core.receive_voice_input(text)
#
# ear = EarShell(on_transcript_callback=on_transcript)
# ear.start()
```

---

## Stage 6: Connecting Ear to LLM Core

The transcript arrives at the LLM Core as a text prefix, added after visual and memory tokens.

```
Full LLM Context per forward pass:

[system prompt]         ~  50 tokens  (fixed)
[memory tokens]         ~ 128 tokens  (retrieved from FAISS)
[visual tokens]         ~  64 tokens  (current scene from Shell 4)
[voice transcript]      ~  10–80 tokens  (current utterance from Ear)
[assistant response]    ~  50–200 tokens  (generated)
─────────────────────────────────────────────────────
Total per turn          ~ 300–500 tokens  (well within 32K limit)
```

### Integration code

```python
# llm_core.py (ear integration section)

def build_context(scene_tokens, memory_tokens, voice_text):
    visual_description = encode_visual_to_text(scene_tokens)  # e.g. "I see a room with..."
    prompt = f"""
<system>
You are an embodied intelligence with eyes and ears.
You see and hear in real time. Respond naturally.
</system>

<memory>
{decode_memory_tokens(memory_tokens)}
</memory>

<vision>
{visual_description}
</vision>

<hearing>
{voice_text}
</hearing>

<response>
"""
    return prompt

def receive_voice_input(voice_text: str):
    scene_tokens  = world_model.get_current_scene_tokens()
    memory_tokens = memory_bank.retrieve(scene_tokens)
    prompt = build_context(scene_tokens, memory_tokens, voice_text)
    response = ollama_stream(prompt, model="qwen2.5vl:7b")
    tts.speak(response)  # stream text to audio
```

---

## Latency Budget — End to End (Speaking → Hearing Response)

| Step | Time |
|---|---|
| You stop speaking | 0 ms baseline |
| VAD detects silence end (100 ms padding) | +100 ms |
| faster-whisper transcription (5s clip, base.en) | +300–600 ms |
| LLM Core first token (Qwen2.5-VL-7B q4, 300-token context) | +200–400 ms |
| TTS first audio word (Piper) | +50–80 ms |
| **Total from end of speech to first audible word** | **650–1,180 ms** |

This is under 1.2 seconds worst case on a single GPU — comparable to a natural conversational pause.

For faster response at the cost of accuracy: switch to `whisper-tiny.en` and reduce padding to 5 chunks (50 ms) → total drops to ~450 ms.

---

## Installation

```bash
# Core audio libraries
pip install sounddevice webrtcvad-wheels faster-whisper

# Wake word (optional)
pip install openwakeword

# TTS output
pip install piper-tts          # fastest
# OR
pip install kokoro-tts         # higher quality

# System audio (Linux / Bazzite)
sudo dnf install portaudio-devel   # for sounddevice on Fedora/Bazzite
```

**Microphone test:**
```bash
python -c "import sounddevice as sd; print(sd.query_devices())"
# Lists all input devices — note the index of your microphone
```

---

## config.yaml Addition

```yaml
ear:
  enabled: true
  sample_rate: 16000
  block_ms: 10
  vad_mode: 2                    # 0-3, higher = more aggressive
  padding_chunks: 10             # 100 ms post-speech silence
  max_speech_seconds: 30
  whisper_model: "base.en"       # swap to "large-v3-turbo" for accuracy
  whisper_device: "cuda"
  whisper_compute: "float16"
  wake_word_enabled: false
  wake_word_model: "hey_jarvis"  # or custom model path
  wake_word_threshold: 0.5
  tts_engine: "piper"            # "piper" | "kokoro" | "coqui"
  tts_voice: "en_US-amy-medium"
```

---

## Updated OIC File Structure

```
oic/
├── core/
│   ├── shell1_photon.py
│   ├── shell2_retinal.py
│   ├── shell3_reflex.py
│   ├── shell4_worldmodel.py
│   ├── shell_ear.py             ← NEW: microphone + VAD + Whisper
│   ├── llm_core.py              ← UPDATED: receives voice transcripts
│   ├── memory_bank.py
│   ├── voice_out.py             ← TTS response output
│   └── wakeword.py              ← OPTIONAL: openWakeWord
├── monitor/
│   ├── server.py                ← UPDATED: ear status panel added
│   ├── static/
│   │   ├── index.html           ← UPDATED: mic activity + transcript display
│   │   ├── monitor.js
│   │   └── style.css
│   └── vqs.py
├── config.yaml                  ← UPDATED: ear section added
└── run_oic.py                   ← UPDATED: starts ear thread alongside eye
```

---

## Visual Monitor — Ear Panel Additions

Add three new panels to the dashboard:

| Panel | Content | Update Rate |
|---|---|---|
| Mic Level | Real-time RMS amplitude bar (0–1) | 100 Hz |
| VAD State | SPEECH / SILENCE indicator with color | 100 Hz |
| Transcript | Last 5 transcribed utterances with timestamps | On new transcript |

---

## Key Numbers Summary

| Property | Value |
|---|---|
| Audio sample rate | 16,000 Hz |
| VAD frame size | 10 ms (160 samples) |
| VAD compute per frame | ~0.05 ms |
| VAD accuracy (WebRTC) | ~95% on clean speech |
| Whisper base.en WER (English) | ~4.2% |
| Whisper base.en VRAM | ~740 MB |
| Whisper large-v3-turbo VRAM | ~1.6 GB |
| End-to-end voice latency | 650–1,180 ms |
| Wake word latency | < 1 ms per frame |
| Memory per hour of audio | ~230 MB raw (discarded after transcription) |
| Total new VRAM from ear | ~740 MB (base.en) |
| New parameters added to OIC | 74M (Whisper base) |
