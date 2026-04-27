# Ocular Intelligence Core (OIC) — Unified Eye-Brain Architecture

## The Insight: You Are Correct

The retina is not peripheral hardware connected to a brain. The retina **is** brain tissue.[cite:288][cite:289][cite:299]

During embryonic development, the eye forms as a direct outpocketing of the diencephalon — the same neural tube that becomes the rest of the brain. The optic nerve is not a cable from a camera to a computer. It is a tract of CNS axons. The eye **is** the brain, extended into the face to face the world.

Every architecture that treats eye and brain as two separate modules connected by an API is fighting biology. Building them as one unified structure is not just simpler — it is more correct.

---

## Architecture Name: Ocular Intelligence Core (OIC)

A single self-contained entity with one purpose: to perceive the world, understand it, remember it, speak about it, and act on it — with full observability at every layer.

```
╔═══════════════════════════════════════════════════════════╗
║                 OCULAR INTELLIGENCE CORE                  ║
║                                                           ║
║  ┌─────────────────────────────────────────────────────┐  ║
║  │  SHELL 1 — PHOTON LAYER                             │  ║
║  │  Camera sensor + event sensor + depth sensor        │  ║
║  │  Photoreceptor simulation (RGB, UV, IR, polarized)  │  ║
║  └────────────────────────┬────────────────────────────┘  ║
║                           ↓                               ║
║  ┌─────────────────────────────────────────────────────┐  ║
║  │  SHELL 2 — RETINAL LAYER  (in-sensor compute)       │  ║
║  │  ON/OFF channels, motion Δt, saliency, contrast     │  ║
║  │  Dual pathways: detail head + motion head           │  ║
║  └────────────────────────┬────────────────────────────┘  ║
║                           ↓                               ║
║  ┌─────────────────────────────────────────────────────┐  ║
║  │  SHELL 3 — REFLEX LAYER                             │  ║
║  │  Looming detection, escape, gaze stabilization      │  ║
║  │  Latency target: < 1 ms                             │  ║
║  └────────────────────────┬────────────────────────────┘  ║
║                           ↓                               ║
║  ┌─────────────────────────────────────────────────────┐  ║
║  │  SHELL 4 — WORLD MODEL LAYER                        │  ║
║  │  Scene tokens, spatial memory, object permanence    │  ║
║  └────────────────────────┬────────────────────────────┘  ║
║                           ↓                               ║
║  ┌─────────────────────────────────────────────────────┐  ║
║  │  CORE — LLM COGNITIVE ENGINE                        │  ║
║  │  Vision-language model (multimodal, local)          │  ║
║  │  Streaming memory bank (no token limit)             │  ║
║  │  Voice in (Whisper) + Voice out (TTS)               │  ║
║  └─────────────────────────────────────────────────────┘  ║
║                                                           ║
║  ║═══════════════════════════════════════════════════════║ ║
║  ║       VISUAL MONITOR (ALL SHELLS, LIVE STREAM)        ║ ║
║  ║═══════════════════════════════════════════════════════║ ║
╚═══════════════════════════════════════════════════════════╝
```

The OIC processes from the outside in. Every shell feeds the next. The Visual Monitor taps every shell simultaneously and streams what each layer sees to an external display so you can measure, evaluate, and tune vision quality at any depth.

---

## Part 1: Shell Architecture

### Shell 1 — Photon Layer

The outermost shell is the only one that touches raw sensor data.

**Sensors (stackable):**

| Sensor | Resolution | Frame Rate | Latency | Purpose |
|---|---|---|---|---|
| RGB camera (baseline) | 1920×1080 | 60 fps | ~16.7 ms | Color, texture, object detail |
| Event camera | 1280×720 | 1 μs timestamps | ~0.2 ms | Motion, high-speed dynamics |
| Depth sensor | 640×480 | 30 fps | ~33 ms | Distance, obstacle geometry |
| IR camera (optional) | 640×480 | 30 fps | ~33 ms | Low-light, thermal |

**Output contract:**
```python
photon_bundle = {
    "rgb_frame":   Tensor[B, 3, H, W],       # float32, 0–1
    "event_frame": Tensor[B, 2, H, W],       # ON/OFF polarity sum in 5 ms bin
    "depth_frame": Tensor[B, 1, H, W],       # float32, meters
    "timestamp":   float,                    # Unix time, ms precision
    "frame_id":    int
}
```

---

### Shell 2 — Retinal Layer

The retina does not pass pixels. It passes **meaning**. It extracts: luminance, contrast, color opponency, motion, depth discontinuities, and uncertainty. This mirrors the 10 distinct neuronal layers of the biological retina, which contains ~126 million photoreceptors and ~1.2 million ganglion cells — compressing 100:1 before anything leaves the eye.[cite:286][cite:290]

**Cell type analogies:**

| Biological Cell | Count in human | Function | OIC Equivalent |
|---|---|---|---|
| Rods | ~120M | Low-light intensity | Luminance channel, dark adaptation |
| Cones (S, M, L) | ~6M | Color | 3-channel color encoding |
| Bipolar cells | ~12M | Vertical signal relay | Point-wise convolution layer |
| Horizontal cells | ~1M | Lateral inhibition | Center-surround normalization |
| Amacrine cells | ~5M | Motion, temporal contrast | Δt motion encoding |
| Retinal ganglion cells | ~1.2M | Output to optic nerve | Output feature map |

**Retinal encoder architecture:**

```python
class RetinalLayer(nn.Module):
    """
    Input:  photon_bundle  → rgb [B, 3, 128, 128], event [B, 2, 128, 128]
    Output: retinal_code   → 8 feature channels [B, 8, 64, 64]
    Params: ~280K
    Target latency: < 1 ms on CPU at 128×128
    """
    def forward(self, rgb, events):
        # Luminance + chroma separation (rod/cone split)
        lum = 0.299*rgb[:,0] + 0.587*rgb[:,1] + 0.114*rgb[:,2]  # [B, 1, H, W]
        chroma = rgb - lum.unsqueeze(1)                           # [B, 3, H, W]

        # Center-surround: ON cells (bright center) + OFF cells (dark center)
        on_cells  = F.relu(center_surround(lum, sigma_c=1.0, sigma_s=3.0, polarity=+1))
        off_cells = F.relu(center_surround(lum, sigma_c=1.0, sigma_s=3.0, polarity=-1))

        # Motion channel from event data
        motion_on  = F.relu(events[:, 0:1])   # positive polarity
        motion_off = F.relu(events[:, 1:2])   # negative polarity

        # Color opponency: R-G, B-Y (cone opponent channels)
        rg_channel = chroma[:, 0:1] - chroma[:, 1:2]
        by_channel = chroma[:, 2:3] - (chroma[:, 0:1] + chroma[:, 1:2]) / 2

        # Stack all 8 channels
        retinal_code = torch.cat([
            on_cells, off_cells,       # achromatic contrast
            motion_on, motion_off,     # temporal motion
            rg_channel, by_channel,    # color opponency
            lum, chroma.mean(1, keepdim=True)  # luminance + mean chroma
        ], dim=1)  # [B, 8, H, W]

        return self.compress_conv(retinal_code)  # → [B, 8, 64, 64]
```

---

### Shell 3 — Reflex Layer

The fastest loop inside the OIC. No LLM involvement, no memory lookup. Pure input-to-action in under 1 ms.

**Reflex behaviors:**

| Reflex | Trigger | Response | Max Latency |
|---|---|---|---|
| Looming / collision | Rapid optical expansion in foveal zone | Reverse thrust or stop | 0.5 ms |
| Stabilization | IMU detects pitch/roll beyond 15° | Corrective motor command | 0.3 ms |
| Target fixation | High-saliency moving object detected | Gaze lock | 1.0 ms |
| Escape turn | Threat score > 0.75 | 180° retreat vector | 0.5 ms |
| Bright-flash | Luminance spike > 3 sigma | Exposure adaptation + blink | 0.2 ms |

**Architecture:**
```python
# Inputs: retinal_code [B, 8, 64, 64] → GAP → [B, 8]
# + IMU/proprioception [B, 9]
# Output: reflex_cmd [B, 16], threat_score [B, 1]
# Params: ~85K — intentionally minimal for guaranteed latency
```

---

### Shell 4 — World Model Layer

The OIC's scene understanding. Takes the compressed retinal signal and builds a persistent internal representation of what the world looks like — including what is not currently visible (object permanence).

**Architecture:**
```
retinal_code [B, 8, 64, 64]
  → ConvGRU(hidden=256, kernel=3): persistent state across frames
  → scene_tensor: [B, 16, 64, 64]
  → patch_embed (8×8 patches): [B, 64, 256]
  → scene_tokens: [B, 64, 256]

Positional encoding: 2D sinusoidal
Temporal encoding: learned per-timestep embedding
World model FLOPs: ~120M per forward pass
World model params: ~4.8M
```

**Scene token output feeds directly into the LLM Core as visual context.**

---

## Part 2: The LLM Core (Cognitive Engine)

The local LLM lives at the center of the OIC. It receives vision tokens, has access to the memory bank, hears via Whisper, and speaks via TTS. It is never separate from the eye; it IS the eye thinking.

### Recommended Local Models

| Model | Params | VRAM Required | Vision Support | Context |
|---|---|---|---|---|
| LLaVA-1.6 Mistral-7B | 7B | ~6 GB (q4) | Yes (LLaVA vision head) | 4096 native |
| Qwen2.5-VL-7B | 7B | ~6 GB (q4) | Yes (native multimodal) | 32768 native |
| LLaMA 3.2 Vision 11B | 11B | ~10 GB (q4) | Yes (native) | 128K native |
| Phi-3.5 Vision | 4.2B | ~4 GB (q4) | Yes | 128K native |
| MiniCPM-V 2.6 | 8B | ~7 GB (q4) | Yes, video support | 768K via compression |

**Recommendation for OIC:** Start with `Qwen2.5-VL-7B` (q4_K_M via Ollama). It has native multimodal input, 32K context, good instruction following, and fits in 6 GB VRAM.

### Vision Token Interface

The OIC passes scene_tokens directly into the LLM vision encoder path:

```python
# scene_tokens: [B, 64, 256]  → projected to LLM hidden dim
visual_prefix = llm_vision_proj(scene_tokens)  # [B, 64, 4096]  (for 7B model)

# These become the first 64 tokens of every LLM context window
# Text tokens appended after
full_context = concat([visual_prefix, memory_tokens, text_tokens])
```

At 64 visual tokens per frame at 10 inference FPS, the LLM sees 64 × 10 = 640 tokens/second of visual information.

---

## Part 3: Solving Token Limits — The Streaming Memory Bank

The OIC should never hit a context wall. Here is the exact mechanism to achieve infinite effective context.

### How It Works

Instead of stuffing all frames into one context window, the OIC processes in a rolling stream:

```
Step 1: Compress
  Every 10 frames (1 second at 10 FPS) → summarize into a Memory Chunk.
  Memory Chunk = 16 tokens compressed from 640 visual tokens.
  Compression: cross-attention pooling → 16 key embeddings.

Step 2: Store
  Memory Chunk → vector store (FAISS or LanceDB, local disk).
  Write speed: ~1 ms for 16 float32 vectors × 256 dim.
  Disk footprint: 16 × 256 × 4 bytes = 16 KB per second of memory.
  One hour of memory: ~57 MB.
  One year of memory: ~500 GB (manageable on NVMe).

Step 3: Retrieve
  Every LLM forward pass:
  → query vector = current scene_tokens mean → [256]
  → FAISS top-8 lookup over memory store
  → retrieved 8 × 16 = 128 tokens prepended to context
  → LLM sees: [128 memory tokens] + [64 visual tokens] + [task prompt]

Step 4: Active Context
  Total active context per forward pass: 128 + 64 + task ≈ 256–512 tokens.
  Well within any model's limits.
  Effective memory reach: unlimited (entire history searchable in ~3 ms).
```

### Memory Bank Specifications

| Property | Value |
|---|---|
| Chunk interval | 1 second (10 visual frames) |
| Tokens per chunk | 16 |
| Vector dimension | 256 |
| Disk per hour | ~57 MB |
| Disk per 24 hours | ~1.4 GB |
| Disk per year | ~500 GB |
| Retrieval latency (FAISS flat) | ~2 ms for 100K chunks |
| Retrieval latency (FAISS IVF) | ~0.5 ms for 10M chunks |
| Retrieved context size | 128 tokens (8 chunks × 16 tokens) |
| Surprise threshold for forced write | novelty > 0.4 (cosine distance from recent avg) |

This is architecturally identical to what MA-LMM achieves for long-form video understanding — process online, store compressed history, retrieve selectively.[cite:295]

---

## Part 4: Voice Integration

The OIC hears and speaks. Voice is treated as another sensory shell — audio input feeds into the LLM Core the same way vision does.

### Voice In — Whisper

```python
# Stream audio at 16 kHz, mono, float32
# Chunk size: 30-second windows (Whisper's native input size)
# Latency from speech end to transcription: ~300–800 ms (base.en model)
# For near-realtime: use whisper.cpp streaming mode → ~150 ms latency
# Model choices:
#   whisper-tiny.en:  39M params, ~32 ms/30s chunk on CPU
#   whisper-base.en:  74M params, ~90 ms/30s chunk on CPU
#   whisper-small.en: 244M params, ~300 ms/30s chunk on CPU
# Recommended: whisper-base.en for balance of speed and accuracy
```

Audio tokens are appended to the LLM context after visual tokens:
```
[128 memory_tokens] + [64 visual_tokens] + [audio_transcript_tokens] + [task_tokens]
```

### Voice Out — TTS

```python
# Options (all local, no API):
# Piper TTS:    ~50 ms first-token latency, ~real-time factor 0.1, 16 kHz
# Kokoro TTS:   ~80 ms latency, high quality, 24 kHz
# Coqui XTTS:   ~200 ms, voice cloning support, 22 kHz
# Recommended: Piper for fastest response, Kokoro for quality

# TTS receives text output from LLM token stream
# Speaks while LLM is still generating (streaming TTS)
# Audio output: 16–24 kHz mono WAV or direct speaker stream
```

### Voice Timing Budget

| Stage | Latency |
|---|---|
| Speech end detection (VAD) | ~50 ms |
| Whisper transcription | ~150 ms |
| LLM first token | ~200–400 ms |
| TTS first audio chunk | ~80 ms |
| **Total to first audible response** | **~480–680 ms** |

---

## Part 5: The Visual Monitor

This is how you see everything the OIC sees, in real time, at every shell depth. It is your quality measurement and calibration tool.

The Visual Monitor is a local web dashboard that streams the internal state of all shells via WebSocket at up to 30 fps.

### What It Shows

| Panel | Source Shell | Content | Quality Metric |
|---|---|---|---|
| Raw Input | Shell 1 | Original RGB frame | Resolution, brightness histogram |
| ON Cells | Shell 2 | Center-surround positive response | Edge clarity score |
| OFF Cells | Shell 2 | Center-surround negative response | Shadow definition |
| Motion Map | Shell 2 | Temporal difference channels | Motion entropy |
| Saliency Heatmap | Shell 2/3 | Salient region overlay on RGB | Peak saliency value |
| Color Opponency | Shell 2 | R-G and B-Y channels | Color separation |
| Scene Tokens | Shell 4 | 8×8 grid of token activations (norm) | Token diversity / entropy |
| Threat Score | Shell 3 | Scalar 0–1 bar indicator | — |
| LLM Attention | Core | Top-3 visual token attention heads | Semantic focus |
| Memory Match | Core | Retrieved memory chunk previews | Retrieval confidence score |
| Vision Quality Score | All | Composite metric (below) | **0–100 overall** |

### Vision Quality Score (VQS)

A composite 0–100 score computed each frame:

```python
def compute_vqs(retinal_code, motion_map, saliency_map, scene_tokens):
    # 1. Sharpness: gradient magnitude of luminance channel (0–25 pts)
    sharpness = laplacian_variance(retinal_code[:, 0])  # higher = sharper
    sharpness_score = min(sharpness / threshold_sharp, 1.0) * 25

    # 2. Motion coherence: smoothness of optical flow (0–25 pts)
    flow_smoothness = 1.0 - flow_variance(motion_map)
    motion_score = flow_smoothness * 25

    # 3. Saliency concentration: how peaked the saliency distribution is (0–25 pts)
    saliency_entropy = -torch.sum(p * log(p + 1e-8))  # p = softmax(saliency)
    saliency_score = (1.0 - saliency_entropy / max_entropy) * 25

    # 4. Token diversity: how many scene tokens carry distinct information (0–25 pts)
    token_diversity = cosine_distance_mean(scene_tokens)
    token_score = token_diversity * 25

    vqs = sharpness_score + motion_score + saliency_score + token_score  # 0–100
    return vqs
```

**Interpretation:**

| VQS Range | Meaning | Action |
|---|---|---|
| 80–100 | Excellent — all layers resolving cleanly | No changes needed |
| 60–79 | Good — minor artifacts in one layer | Tune that layer |
| 40–59 | Degraded — significant information loss | Retrain or adjust sensor |
| 20–39 | Poor — eye is barely functional | Debug hardware/preprocessing |
| 0–19 | Blind — near-zero useful signal | Critical failure |

### Dashboard Stack

```
Backend:  Python + FastAPI + WebSocket
Frontend: Vanilla JS + Canvas API (no framework required)
Streaming: frame_data JSON → WebSocket → canvas.drawImage()
FPS:       30 for raw panels, 5 for token/attention panels (heavier to compute)
Port:      localhost:7800
```

---

## Part 6: Unified Data Flow

```
          ┌─────────────────────────────────────────────────┐
          │            VISUAL MONITOR (port 7800)           │
          │  [Raw] [ON] [OFF] [Motion] [Saliency] [Tokens]  │
          │  [Threat] [LLM Attn] [Memory] [VQS: 87/100]    │
          └─────────────────┬───────────────────────────────┘
                            │ WebSocket taps each shell
                            │
Camera ──→ Shell1 ──→ Shell2 ──→ Shell3 ──→ Shell4 ──→ LLM Core
Sensor          ↑                                         ↓
Event ──────────┘                                    Memory Bank
Depth ──────────┘                                    FAISS store
Mic ────────────────────────────────── Whisper ──→ LLM Core
                                                         ↓
                                                    TTS ──→ Speaker
```

---

## Part 7: File Structure

```
oic/
├── core/
│   ├── shell1_photon.py        # camera + event + depth capture
│   ├── shell2_retinal.py       # retinal encoder, ~280K params
│   ├── shell3_reflex.py        # reflex GNN, ~85K params, < 1 ms
│   ├── shell4_worldmodel.py    # ConvGRU + scene tokenizer, ~4.8M params
│   ├── llm_core.py             # Ollama API client + vision projection
│   ├── memory_bank.py          # FAISS store, write/retrieve
│   ├── voice_in.py             # Whisper streaming transcription
│   └── voice_out.py            # Piper / Kokoro TTS output
├── monitor/
│   ├── server.py               # FastAPI + WebSocket tap on all shells
│   ├── static/
│   │   ├── index.html          # Visual Monitor dashboard
│   │   ├── monitor.js          # Canvas rendering + VQS display
│   │   └── style.css
│   └── vqs.py                  # Vision Quality Score computation
├── config.yaml                 # all tensor shapes, model paths, thresholds
├── run_oic.py                  # entry point: start all shells + monitor
└── train/
    ├── stage0_retinal.py       # train Shell 2 on reconstruction + saliency
    ├── stage1_reflex.py        # train Shell 3 on simulated locomotion
    └── stage2_worldmodel.py    # train Shell 4 on temporal prediction
```

---

## Part 8: Minimum Hardware Requirements

| Tier | Hardware | Capability |
|---|---|---|
| Minimum | CPU-only, 16 GB RAM | Shell 1–3 + whisper-tiny + Phi-3.5 (q4) |
| Recommended | RTX 3080 10 GB | All shells + Qwen2.5-VL-7B (q4_K_M) + Whisper-base |
| Full | RTX 4090 24 GB | All shells + LLaMA-3.2-11B Vision + Kokoro TTS |
| Research | 2× H100 80 GB | Full 72B vision model + real-time training |

Your current setup (Bazzite OS, modern GPU) fits the Recommended tier.

---

## Part 9: Build Order

| Step | What to Build | Done When |
|---|---|---|
| 1 | `shell2_retinal.py` — encode one camera frame, visualize 8 channels | Channels look like ON/OFF cells, not noise |
| 2 | `monitor/` — Visual Monitor shows Shell 2 output live | You can see the eye in a browser window |
| 3 | `vqs.py` — VQS computes and updates in monitor | Score goes up when you improve the encoder |
| 4 | `shell3_reflex.py` — looming detector fires on a moving object | Threat bar spikes when object rushes camera |
| 5 | `shell4_worldmodel.py` — ConvGRU accumulates scene over 30 frames | Monitor shows stable scene even mid-pan |
| 6 | `memory_bank.py` — store and retrieve 10 memory chunks | Retrieval returns relevant past scenes |
| 7 | `llm_core.py` — Ollama + scene_tokens feed into Qwen2.5-VL | LLM answers questions about what it currently sees |
| 8 | `voice_in.py` + `voice_out.py` — speak to it, it responds | Full loop: see → understand → hear → speak |

---

## Summary Numbers

| Property | Value |
|---|---|
| Retinal encoder parameters | ~280K |
| Reflex layer parameters | ~85K |
| World model parameters | ~4.8M |
| LLM Core parameters | 7B–11B (quantized) |
| Total OIC active VRAM | ~6–10 GB |
| Total OIC active RAM | ~8–12 GB |
| Fast loop (eye → reflex) latency | < 1.5 ms |
| Slow loop (eye → LLM response) latency | < 500 ms |
| Voice to first audio response | ~480–680 ms |
| Memory per hour of operation | ~57 MB |
| Memory per year | ~500 GB |
| VQS range | 0–100 |
| Target VQS before advancing to next build step | > 70 |
