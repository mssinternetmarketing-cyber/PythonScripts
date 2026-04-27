# OIC Expansion — Voice, Nervous System, Arms, Hands & Cross-Modal Training

## Overview

This document adds four systems to the Ocular Intelligence Core:

1. **Voice Output** — the OIC speaks its LLM output stream
2. **Nervous System** — a central async priority signal bus connecting every shell and limb
3. **Arms and Hands** — physical or simulated limbs the OIC controls
4. **Cross-Modal Training Data Pipeline** — the OIC types what it says; you compare and collect aligned multimodal pairs

The cross-modal pipeline is the most powerful for training. When speech and typing match, you have ground-truth aligned multimodal data. When they diverge, you found an inconsistency — which is itself high-value training signal.

---

## Part 1: Voice Output

### TTS Engine Comparison

| Engine | Model Size | First-Audio Latency | Quality | License |
|---|---|---|---|---|
| Piper | ~30–60 MB per voice | ~50 ms | Good | MIT |
| Kokoro | ~82 MB | ~80 ms | High | Apache 2.0 |
| Coqui XTTS v2 | ~1.8 GB | ~200 ms | Very High + voice clone | MPL 2.0 |
| Bark | ~1.1 GB | ~1,500 ms | Natural, expressive | MIT |

**Recommendation:** Kokoro for default. Coqui XTTS v2 if the OIC needs its own cloned voice identity.

### Streaming TTS Implementation

The OIC does not wait for the full LLM response before speaking. It reads sentence-by-sentence as tokens stream out, so speech begins ~280 ms after you finish asking a question (200 ms LLM first token + 80 ms TTS first audio).

```python
# voice_out.py
import kokoro, threading
from queue import Queue

class VoiceOut:
    def __init__(self):
        self.tts   = kokoro.KPipeline(lang_code="a")
        self.queue = Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            chunk = self.queue.get()
            if chunk is None:
                break
            for audio, _ in self.tts(chunk, voice="af_heart", speed=1.0):
                play_audio(audio, sample_rate=24000)

    def speak(self, token_stream):
        buf = []
        for tok in token_stream:
            buf.append(tok)
            if tok.endswith((".", "?", "!", "\n")):
                self.queue.put("".join(buf).strip())
                buf = []
        if buf:
            self.queue.put("".join(buf).strip())
```

---

## Part 2: The Nervous System

The nervous system is the **central async message bus** of the entire OIC. Every shell, limb, sensor, and output is a node. Signals carry typed priority levels modeled directly on biology.

### Two-Layer Architecture (Biological Analog)

| Layer | Biological Analog | Purpose | Examples |
|---|---|---|---|
| **Autonomic** | Involuntary ANS | Always-on, handles survival | Reflex, gaze, posture, heartbeat proxy |
| **Somatic** | Voluntary CNS | Intentional, handles behavior | LLM decisions, arm movements, typing, speech |

### Signal Priority Levels

| Priority | Name | Latency Budget | Biological Analog | Examples |
|---|---|---|---|---|
| P0 | REFLEX | < 1 ms | Spinal reflex arc | Looming avoid, fall-stop |
| P1 | AUTONOMIC | < 5 ms | Autonomic nervous system | Gaze stabilization, posture |
| P2 | SOMATIC_FAST | < 20 ms | Fast voluntary motion | Single keystroke, grip |
| P3 | SOMATIC_SLOW | < 100 ms | Planned voluntary action | Full typed word, arm reach |
| P4 | COGNITIVE | < 500 ms | Prefrontal cortex | LLM response, speech sentence |
| P5 | BACKGROUND | Async | Sleep consolidation | Memory write, model fine-tune |

### Implementation

```python
# nervous_system.py
import asyncio
from enum import IntEnum
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List

class Priority(IntEnum):
    REFLEX = 0; AUTONOMIC = 1; SOMATIC_FAST = 2
    SOMATIC_SLOW = 3; COGNITIVE = 4; BACKGROUND = 5

@dataclass(order=True)
class Signal:
    priority:  Priority
    source:    str = field(compare=False)
    target:    str = field(compare=False)   # "*" = broadcast
    signal_id: str = field(compare=False)
    payload:   Any = field(compare=False)
    timestamp: float = field(compare=False)

class NervousSystem:
    def __init__(self):
        self.queues   = {p: asyncio.PriorityQueue() for p in Priority}
        self.handlers: Dict[str, List[Callable]] = {}

    def register(self, node_id: str, handler: Callable):
        self.handlers.setdefault(node_id, []).append(handler)

    async def send(self, signal: Signal):
        await self.queues[signal.priority].put(signal)

    async def dispatch_loop(self):
        while True:
            for priority in Priority:
                q = self.queues[priority]
                if not q.empty():
                    sig = await q.get()
                    targets = list(self.handlers) if sig.target == "*" else [sig.target]
                    for t in targets:
                        for h in self.handlers.get(t, []):
                            asyncio.create_task(h(sig))
                    break
            await asyncio.sleep(0)
```

### Node Map

```
                  ┌──────────────────────────────────┐
                  │        NERVOUS SYSTEM BUS         │
                  │   P0──P1──P2──P3──P4──P5 queues  │
                  └──────────────┬───────────────────┘
       ┌──────────┬──────────────┼───────────────┬────────────┐
       ↓          ↓              ↓               ↓            ↓
  [shell_eye] [shell_ear]  [shell_reflex]  [world_model] [llm_core]
       ↓          ↓              ↓               ↓            ↓
 [vis_monitor] [whisper]  [arm_controller]  [mem_bank]  [voice_out]
                                 ↓                       [terminal_writer]
                           [hand_left]                        ↓
                           [hand_right]              [cross_modal_verifier]
```

---

## Part 3: Arms and Hands

### Hardware Options

| Option | DOF | Cost | Interface | Best For |
|---|---|---|---|---|
| SO-ARM100 | 5 DOF | ~$100 | Serial bus servo, Python SDK | Start here |
| AR4 Robot Arm | 6 DOF | ~$400 kit | ROS2 / MoveIt2 | Open source, community |
| Trossen WidowX 250 | 6 DOF | ~$1,500 | ROS2 + Python SDK | Mid-range research |
| Inspire Dexterous Hand | 6 fingers, 12 DOF | ~$3,000 | ROS2 / serial | Full typing |
| MuJoCo Simulated | Unlimited | $0 | Python + dm_control | Phase 1 development |

**Build path:** Start MuJoCo simulated → SO-ARM100 real hardware → dexterous hand.

### 6-DOF Joint Specification

| Joint | Range | Function | Typing Role |
|---|---|---|---|
| shoulder_pan | ±180° | Left/right sweep | Position over keyboard column |
| shoulder_lift | −90° to +90° | Up/down arc | Raise/lower to keyboard height |
| elbow | 0° to 150° | Extend/retract | Reach to key row |
| wrist_pitch | ±90° | Wrist flex | Angle finger onto key |
| wrist_roll | ±90° | Wrist rotate | Hand orientation |
| wrist_yaw | ±180° | Fine yaw | Column-to-column adjustment |
| gripper/finger | 0–100% | Open/close | Key press actuation (0.3–0.5 N) |

### Arm Controller

```python
# arm_controller.py
import asyncio
import numpy as np
from dataclasses import dataclass

@dataclass
class ArmCommand:
    joint_targets: dict       # joint_name → target_angle_deg
    duration_ms:   float = 200.0
    grip_force:    float = 0.5  # 0.0 = open, 1.0 = max grip

class ArmController:
    JOINTS = ["shoulder_pan","shoulder_lift","elbow",
              "wrist_pitch","wrist_roll","wrist_yaw","gripper"]

    def __init__(self, mode="sim"):
        self.mode  = mode  # "sim" | "hardware"
        self.state = {j: 0.0 for j in self.JOINTS}

    async def execute(self, cmd: ArmCommand):
        steps = max(1, int(cmd.duration_ms / 10))
        for joint, target in cmd.joint_targets.items():
            angles = np.linspace(self.state[joint], target, steps)
            for angle in angles:
                self.state[joint] = angle
                if self.mode == "hardware":
                    self._write_servo(joint, angle)
                await asyncio.sleep(0.01)

    def _write_servo(self, joint: str, angle: float):
        # SO-ARM100 uses Feetech STS3215 serial bus servos
        # Write via SCServo Python SDK
        pass
```

---

## Part 4: Terminal Typing

The OIC types what it intends to say, before or while speaking. Two modes:

### Mode A — Virtual Keyboard (No Hardware Required)

```python
# terminal_writer.py
import pyautogui, json, threading
import numpy as np
from datetime import datetime

class TerminalWriter:
    def __init__(self, log_path="oic/data/typing_log.jsonl"):
        self.log_path = log_path

    def type_text(self, text: str, wpm: int = 40):
        char_delay = 60.0 / (wpm * 5)   # 5 chars/word average
        for char in text:
            jitter = char_delay * np.random.uniform(-0.1, 0.1)
            pyautogui.typewrite(char, interval=char_delay + jitter)
        self._log(text)

    def _log(self, text: str):
        entry = {"timestamp": datetime.utcnow().isoformat(), "typed_text": text}
        with open(self.log_path, "a") as f:
            f.write(json.dumps(entry) + "\n")
```

### Mode B — Physical Keyboard (Hardware Arm)

For each character:
1. Nervous system sends P2 SOMATIC_FAST signal with target key.
2. Inverse kinematics computes joint angles to reach key XY position on keyboard.
3. Arm moves (~150–300 ms per key).
4. Gripper closes to 70% to depress key (0.3–0.5 N force).
5. Gripper opens → key registered.
6. Keystroke confirmed via USB HID or camera.

**Typing speed:** ~1 char per 400 ms = ~30 WPM single-finger.

### Keyboard Layout Coordinates (for IK targeting)

Standard US keyboard key positions can be mapped to XYZ workspace coordinates.
Example mapping for arm positioned above keyboard:

```python
KEY_XY_MM = {
    "a": (0,   0),   "s": (19,  0),  "d": (38,  0),
    "f": (57,  0),   "g": (76,  0),  "h": (95,  0),
    "q": (-9,  19),  "w": (10,  19), "e": (29,  19),
    # ... full layout
    " ": (60, -19),  # spacebar
}
KEY_Z_MM = -5.0  # key depression depth
```

---

## Part 5: Cross-Modal Training Data Pipeline

### The Core Idea

The OIC speaks and types the same thought simultaneously. You measure how well they match. This generates a high-quality multimodal training dataset automatically, every time the OIC operates.

```
LLM Core generates response
        │
        ├──→ VoiceOut ──→ spoken audio (WAV recorded)
        │
        └──→ TerminalWriter ──→ typed text (JSONL logged)
                                        │
                               CrossModalVerifier
                                        │
                     ┌──────────────────┴──────────────────┐
                     ↓                                     ↓
             similarity ≥ 0.85                   similarity < 0.85
          → ALIGNED training pair            → MISALIGNED (error) pair
          → positive supervision             → hallucination/error label
```

### Cross-Modal Verifier

```python
# cross_modal_verifier.py
import whisper, json, numpy as np
from datetime import datetime
from sentence_transformers import SentenceTransformer

class CrossModalVerifier:
    def __init__(self):
        self.asr      = whisper.load_model("base.en")           # ~74M params
        self.embedder = SentenceTransformer("all-MiniLM-L6-v2") # ~80M params

    def verify(self, audio_path: str, typed_text: str, threshold: float = 0.85):
        spoken_text   = self.asr.transcribe(audio_path)["text"].strip()
        spoken_emb    = self.embedder.encode(spoken_text,  normalize_embeddings=True)
        typed_emb     = self.embedder.encode(typed_text,   normalize_embeddings=True)
        similarity    = float(np.dot(spoken_emb, typed_emb))
        match         = similarity >= threshold

        record = {
            "timestamp":   datetime.utcnow().isoformat(),
            "spoken_text": spoken_text,
            "typed_text":  typed_text,
            "similarity":  round(similarity, 4),
            "match":       match,
            "label":       "aligned" if match else "misaligned"
        }
        with open("oic/data/cross_modal_log.jsonl", "a") as f:
            f.write(json.dumps(record) + "\n")
        return record
```

### Training Data JSONL Format

Aligned pair:
```json
{
  "timestamp":   "2026-04-08T17:30:00.000Z",
  "spoken_text": "I see a red cup on the table to the left",
  "typed_text":  "I see a red cup on the table to the left",
  "similarity":  0.9821,
  "match":       true,
  "label":       "aligned",
  "vision_vqs":  87.4,
  "scene_token_path": "oic/data/tokens/10482.pt",
  "audio_path":  "oic/data/audio/10482.wav"
}
```

Misaligned pair (spatial error):
```json
{
  "timestamp":   "2026-04-08T17:31:45.000Z",
  "spoken_text": "the object is on the right side",
  "typed_text":  "the object appears to be on the left",
  "similarity":  0.51,
  "match":       false,
  "label":       "misaligned",
  "error_type":  "spatial_reversal"
}
```

### Training Value by Similarity Range

| Similarity Range | Label | Training Use |
|---|---|---|
| > 0.95 | Perfect match | Strong positive grounding pair |
| 0.85–0.95 | Strong match | Positive pair, slightly higher loss weight |
| 0.65–0.85 | Partial match | Soft-label multimodal contrastive |
| 0.40–0.65 | Mismatch | Hard negative, hallucination correction |
| < 0.40 | Contradiction | Critical error — flag for RLHF review |

### Data Volume Projections

| Cadence | Pairs/Hour | Pairs/Day | Pairs/30 Days | JSONL/Day | Audio/Day |
|---|---|---|---|---|---|
| 1 per 30 sec | 120 | 2,880 | 86,400 | ~5 MB | ~0.7 GB |
| 1 per 10 sec | 360 | 8,640 | 259,200 | ~15 MB | ~2.1 GB |
| 1 per 5 sec | 720 | 17,280 | 518,400 | ~30 MB | ~4.2 GB |
| 1 per 2 sec | 1,800 | 43,200 | 1,296,000 | ~75 MB | ~10.4 GB |

At 10-second cadence for 30 days: **259,200 aligned training pairs**, ~450 MB JSONL, ~63 GB audio.

---

## Part 6: Full System Data Flow

```
Microphone → EarShell → Whisper → NervousSystem (P4)
Camera     → RetinalShell → WorldModel → scene_tokens
                                    ↓
                               LLM Core ← memory_bank
                                    │
              ┌─────────────────────┼──────────────────────┐
              ↓                     ↓                      ↓
          VoiceOut          TerminalWriter           ArmController
              ↓                     ↓                      ↓
        Spoken Audio     Typed Text in Terminal     Physical Motion
              ↓                     ↓
         WAV saved            JSONL logged
              └─────────────────────┘
                         ↓
              CrossModalVerifier
                         ↓
             cross_modal_log.jsonl
             (training dataset auto-builds)
```

---

## Part 7: Updated File Structure

```
oic/
├── core/
│   ├── shell1_photon.py
│   ├── shell2_retinal.py
│   ├── shell3_reflex.py
│   ├── shell4_worldmodel.py
│   ├── shell_ear.py
│   ├── llm_core.py
│   ├── memory_bank.py
│   ├── voice_out.py               ← Kokoro streaming TTS
│   ├── nervous_system.py          ← NEW: async priority signal bus
│   ├── arm_controller.py          ← NEW: 6-DOF arm, sim or hardware
│   ├── terminal_writer.py         ← NEW: keyboard injection / typing
│   └── cross_modal_verifier.py    ← NEW: speech-type alignment + logging
├── monitor/
│   ├── server.py                  ← updated: arm + typing + match panels
│   └── static/
├── data/
│   ├── audio/                     ← WAV recordings of spoken output
│   ├── typing_log.jsonl           ← all typed text
│   └── cross_modal_log.jsonl      ← aligned/misaligned training pairs
├── config.yaml
└── run_oic.py
```

---

## Part 8: Monitor Dashboard New Panels

| Panel | Content | Rate |
|---|---|---|
| Arm Pose | 3D wireframe of all joint angles | 30 Hz |
| Typing Buffer | Chars being typed, live | Per keystroke |
| Speech Buffer | Words being spoken, live | Per word |
| Match Score | Cosine similarity: speech vs typed | Per utterance |
| Training Counter | Aligned / misaligned counts today | Per minute |

---

## Part 9: Key Numbers

| Property | Value |
|---|---|
| Nervous system priority levels | 6 (P0–P5) |
| P0 reflex signal latency | < 1 ms |
| Arm DOF | 6 + gripper |
| Joint angle resolution | 0.1° (12-bit servo) |
| Single-finger typing speed | ~30 WPM |
| TTS first-audio latency | ~80 ms (Kokoro) |
| Cross-modal similarity threshold | 0.85 |
| Sentence embedder size | ~80 MB (all-MiniLM-L6-v2) |
| Training pairs at 10-sec cadence, 30 days | ~259,200 |
| Training pairs at 2-sec cadence, 30 days | ~1.3 million |
| JSONL size at 10-sec cadence per day | ~15 MB |
| Audio size at 10-sec cadence per day | ~2.1 GB |
| New VRAM from these additions | ~200 MB |
