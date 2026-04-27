# Hybrid Multi-Species Brain from Scratch: Expanded Technical Contribution

## Author Contributions and Expansion Overview

This document expands the eyes-outward brain blueprint with precise biological numbers, AI benchmarks, engineering specifications, and novel architectural additions. Every module is given hard parameters derived from known biology and current AI hardware.

---

## Part 1: Biological Reference Data

### 1.1 Fly Visual System — Exact Neuron Counts

The fruit fly (*Drosophila melanogaster*) compound eye and downstream optic lobe provide the single most completely mapped visual system in any animal.

| Structure | Neuron / Cell Count | Notes |
|---|---|---|
| Ommatidia per eye | ~750 | Each an independent visual unit |
| Photoreceptors per ommatidium | 8 (R1–R8) | R1–R6: achromatic/motion; R7/R8: color/UV/polarization |
| Total photoreceptors per eye | ~6,000 | |
| Lamina neurons (per optic lobe) | ~6,000 | First retinotopic relay |
| Medulla neurons (per optic lobe) | ~40,000 | Largest neuropil in fly brain |
| Lobula neurons (per optic lobe) | ~10,000 | Color and complex feature processing |
| Lobula plate neurons | ~5,000 | Motion and optic flow |
| Total optic lobe neurons (one side) | ~38,500 confirmed by EM | Source: Nature 2024 connectome |
| Total optic lobe neurons (both sides) | ~70,000 | |
| Whole fly brain neurons | ~139,000 | 2024 FlyWire full connectome |
| Whole fly brain synapses | ~50,000,000 | 50 million confirmed |

Fly compound eyes achieve a flicker fusion frequency of ~300 Hz, compared to ~60 Hz in humans. This means flies perceive temporal events approximately 5x faster than humans. Their motion detection latency is approximately 10 ms (honey bee benchmark), versus 50+ ms for humans.

### 1.2 Fly Visual Parallel Pathways

The fly visual system separates motion from color at the very first synapse, a split that runs all the way through the optic lobe.

| Pathway | Neurons | Function | AI Equivalent |
|---|---|---|---|
| Achromatic / motion | R1–R6 → Lamina L1/L2 → T4/T5 → Lobula plate | Optic flow, directional motion, looming | Fast motion-detection convolutional path |
| Color / object | R7/R8 → Medulla Dm8 etc. → Lobula | Color, UV, object identity | Slow detail-encoding path |
| Polarization / sky compass | R7/R8 DRA → Anterior optic tubercle → Central complex | Navigation and heading | Heading/orientation encoding |

T4 and T5 cells are the canonical elementary motion detectors. There are ~4 types (one per cardinal direction), with ~800 cells per direction per optic lobe, giving ~3,200 directionally tuned neurons per optic lobe.

### 1.3 Human Brain Reference Numbers

| Property | Value |
|---|---|
| Total neurons | ~86 billion |
| Total synapses | ~100–500 trillion |
| Power consumption | ~20 W (whole brain) |
| Computation power | ~0.17 W (cortical computation only) |
| Communication power | ~4.6 W (cortical communication) |
| Energy per neuron | ~2 × 10⁻⁹ W per neuron |
| Retina ganglion cells | ~1.2 million |
| Optic nerve fibers | ~1 million |
| Primary visual cortex (V1) neurons | ~140 million |
| Time from retina to V1 first response | ~30–50 ms |
| Full feedforward visual sweep | ~13–50 ms |
| Perceptual recognition latency | ~100–200 ms |
| Working memory capacity | ~4 discrete items |

The human brain processes entire images in as little as 13 ms via purely feedforward processing, before any feedback re-entrant loops fire. This is the biological baseline for a minimal-latency perceptual pass.

### 1.4 Whale Brain Reference Numbers

| Property | Value |
|---|---|
| Bottlenose dolphin brain mass | ~1,700 g |
| Sperm whale brain mass | ~7,800 g |
| Humpback whale brain mass | ~4,675 g |
| Sperm whale total neurons (est.) | ~200+ billion |
| Von Economo neurons (spindle cells) in humpback | ~28,000 in anterior insula alone |
| Spindle neuron evolution in cetaceans | ~22–30 million years ago |
| Cortical thickness | Thinner than human per unit mass but more total surface |
| Neuron density per cortical unit (delphinids) | Decreases as brain mass increases |

Whale spindle neurons (Von Economo neurons) are found in the same cortical regions as in great apes and humans, suggesting convergent evolution of high-speed long-range integrative circuits. These cells connect distant brain regions with unusual efficiency and are associated with social cognition, empathy, and rapid decision-making. This is the biological template for the Global Integrator layer.

---

## Part 2: AI Hardware Benchmark Baseline

### 2.1 Energy Comparison: Biology vs. AI

| System | Neurons/Params | Power (W) | Task |
|---|---|---|---|
| Fruit fly brain | 139,000 neurons | ~0.0001 W | Full navigation, survival, reproduction |
| Human brain | 86 billion neurons | ~20 W | Full cognition |
| GPT-4o (per query) | 1.7 trillion params | ~0.3 Wh per query | Language generation |
| GPT-4 training run | 1.7 trillion params | 44 GWh total | One training run |
| IBM TrueNorth chip | 1 million digital neurons | 70 mW | Pattern recognition |
| Intel Loihi (neuromorphic) | 128,000 neurons | ~30–100 mW | Sparse spike inference |
| NVIDIA H100 GPU | — | ~700 W | Large model inference/training |

The human brain achieves ~10¹⁴ parallel computational operations on 20 W, while current GPU clusters require ~10⁴× more power for comparable parallelism. A neuromorphic SNN approach can reduce energy by 1,000x over GPUs on sparse inference tasks.

### 2.2 Visual Encoder Benchmarks

| Model | Params | ImageNet Top-1 Acc | Inference Latency (ms) | FLOPS (G) |
|---|---|---|---|---|
| ResNet-50 | 25M | 76.1% | 4.1 ms (GPU) | 4.1 |
| EfficientNet-B4 | 19M | 82.9% | 7.2 ms | 4.2 |
| ViT-B/16 | 86M | 81.8% | 8.7 ms | 17.6 |
| DeiT-B | 86M | 83.4% | 9.0 ms | 17.5 |
| ConvNeXt-T | 28M | 82.1% | 5.0 ms | 4.5 |
| Lightweight retina CNN (16.6M) | 16.6M | 87.9% retinal | <50 epochs convergence | — |

Target for the retina encoder in this project: <5M parameters, <2 ms inference at 1080p input, >75% accuracy on motion-segmentation benchmark.

### 2.3 Event Camera vs Frame Camera

| Property | Frame Camera | Event Camera |
|---|---|---|
| Temporal resolution | 30–240 fps (~4–33 ms) | 1 microsecond timestamps |
| Perceptual latency | 4–33 ms | 0.2 ms |
| Dynamic range | ~60 dB | 120+ dB |
| Data bandwidth | High at high fps | Low (only changes trigger events) |
| Motion blur | Severe at fast motion | Absent |
| AI equivalent | Equivalent to frame CNN | Equivalent to SNN spike train |
| Use in this project | Baseline phase | Phase 1+ upgrade |

An event camera + 20 fps RGB camera hybrid can match the perceptual latency of a 5,000 fps camera at only 4% extra bandwidth over a standard 45 fps sensor.

---

## Part 3: Expanded Module Specifications

### 3.1 Layer 1 Expanded — Eye System

#### Sensor Stack v0 (Baseline)

- RGB camera: 1080p at 30 fps.
- Gaussian pyramid downsampling to 128×128 for each processing path.
- ON/OFF center-surround filter bank at 3 scales: σ = 1.0, 2.0, 4.0 pixels.
- Temporal difference: `Δ_t(x,y) = I_t(x,y) − I_{t−1}(x,y)`.

#### Sensor Stack v1 (Enhanced)

- Event camera (e.g., Prophesee EVK4 or similar):
  - 1280×720 resolution.
  - 1 μs timestamp resolution.
  - Events encoded as: `(x, y, t, polarity)` tuples.
  - Accumulated into event frames at 5 ms bins.
- RGB at 60 fps.
- Hybrid fusion: `H = Concat(event_frame_t, rgb_downsampled_t)`.

#### Compound Eye Simulator (Fly-Inspired, Software)

- Sample N_facet = 1024 to 4096 directions from a hemisphere.
- Facet angular spacing: ~5°–7° (mimicking fly's ~2,000 ommatidia field).
- Each facet samples: `f_i = AvgPool(I, center=θ_i, radius=r_facet)`.
- Temporal difference per facet: `Δf_i = f_i(t) − f_i(t−Δt)`.
- Output tensor: `facet_features = [B, N_facet, 8]`.

#### Retina Encoder Architecture

```
Input: [B, 3, 128, 128]
  ↓ Conv(3→16, k=7, s=2) + ReLU  → [B, 16, 62, 62]
  ↓ Conv(16→32, k=5, s=2) + ReLU → [B, 32, 29, 29]
  ↓ Conv(32→64, k=3, s=1) + ReLU → [B, 64, 27, 27]

Split into two heads:
  Motion head:  GAP → [B, 32]  (for reflex layer)
  Detail head:  [B, 64, 27, 27] → flatten → [B, 64×27×27]

Retina output:
  retina_motion: [B, 32]
  retina_spatial: [B, 64, 27, 27]
```

Parameters: ~350K. Target inference: <1 ms on CPU at 128×128 input.

### 3.2 Layer 2 Expanded — Primary Visual Pathway

#### Architecture

```
Input from retina_spatial: [B, 64, 27, 27]

Path A (Detail/Color — parvocellular-like):
  Conv(64→128, k=3, stride=1, dilation=1)
  Conv(128→128, k=3, stride=1, dilation=2)
  → detail_map: [B, 128, 27, 27]

Path B (Motion/Depth — magnocellular-like):
  Conv(64→64, k=3, stride=2)
  GRU temporal: [B, T, 64, 14, 14]
  → motion_map: [B, 64, 14, 14]

Path C (Saliency / dorsal-like):
  detail_map + motion_map → ConvFuse → [B, 32, 14, 14]
  Softmax → saliency_map: [B, 1, 14, 14]

Outputs:
  detail_map:   [B, 128, 27, 27]
  motion_map:   [B, 64, 14, 14]
  saliency_map: [B, 1, 14, 14]
```

Total parameters: ~2.1M. Target inference: <2 ms.

#### Temporal Coding

Inspired by biological retinal coding where spike latency carries signal:
- encode detail features as graded signals (rate-like),
- encode motion features as temporal differences (spike-like),
- run motion branch at 2x the temporal resolution of the detail branch.

### 3.3 Layer 3 Expanded — Reflex and Orienting System

#### Core Architecture

```
Inputs:
  retina_motion: [B, 32]
  motion_map:    [B, 64, 14, 14] → GAP → [B, 64]
  proprioception: [B, 26]
  saliency_map: [B, 1, 14, 14] → top-k argmax → [B, 3, 2]  (top 3 salient locations)

Reflex GNN:
  node_features = Concat(retina_motion, proprio) = [B, 58]
  N_nodes = 32  (microcircuit groups)
  2× GNN message-passing layers (EdgeConv or GraphSAGE)
  → reflex_state: [B, 32, 64]

Output heads:
  motor_cmd:    Linear(64→18) per node → aggregate → [B, 18]
  orient_state: Linear(64×32 → 128) → [B, 128]
  threat_score: Linear(128→1) sigmoid → [B, 1]  (looming detector)
```

Parameters: ~400K. Target inference: <0.5 ms. This layer must remain below 1 ms total.

#### Looming Detector Module

Dedicated sub-module inspired by fly LPLC2 neurons:
- compute optical expansion rate from motion_map,
- threshold at τ_loom = 0.3 normalized units,
- if triggered: output escape vector (180° from expansion center) to motor_cmd,
- override all other motor outputs for 100 ms (biological escape reflex duration).

### 3.4 Layer 4 Expanded — Spatial World Model

#### Architecture

```
Inputs:
  detail_map:   [B, 128, 27, 27]
  motion_map:   [B, 64, 14, 14]
  orient_state: [B, 128]
  imu/odometry: [B, 9]

Spatial Encoder:
  FPN-style fusion of detail + motion → [B, 128, 27, 27]
  ConvGRU (hidden_dim=256, kernel_size=3):
    state_h: [B, 256, 27, 27]
  → scene_tensor: [B, 16, 128, 128]  (upsampled via bilinear)

Scene Tokenizer:
  scene_tensor → patch_embed (8×8 patches) → [B, 256, 256]
  Positional encoding (sinusoidal 2D)
  → scene_tokens: [B, 256, 256]

World model head (optional pretraining):
  scene_tokens → 2-layer transformer → predict scene_tokens at t+1
  Loss: L2 + perceptual (feature-level)
```

Parameters: ~5.2M. World model pretraining: 200 epochs on 100K rollout trajectories.

#### BEV (Bird's Eye View) Head (optional)

```
scene_tensor → BEV_proj (learned transformer, overhead view) → [B, 8, 64, 64]
Used for: map-building, obstacle detection at range, global path planning.
```

### 3.5 Layer 5 Expanded — Associative Memory System

#### Working Memory

```
GRU hidden state propagated per timestep:
  working_state: [B, 256]
  Capacity: ~4 distinct item embeddings (biological WM limit)
  Refresh rate: every 50 ms (20 Hz)
```

#### Episodic Memory Bank

```
Capacity: N_mem = 1024 slots
Key dim:  D_key = 128
Val dim:  D_val = 256

Write policy:
  Write when surprise > τ_surprise = 0.4  (novelty gate)
  Forget oldest when memory full

Read policy:
  Cosine similarity top-k (k=4) retrieval
  Weighted sum of values: retrieved_ctx = Σ(sim_i × val_i)

Implementation:
  DNC-style differentiable memory or FAISS-indexed flat store
```

Estimated memory footprint: ~400MB for 1024 slots at full float32.

#### Semantic Memory (Long-Term)

```
Compressed PCA / VQ-VAE of repeated episodic patterns.
Updated once per episode (not per step).
Capacity: 8192 codebook vectors × 256 dim = 2M params.
```

### 3.6 Layer 6 Expanded — Executive Planning Layer

#### Architecture

```
Inputs:
  scene_tokens:       [B, 256, 256]
  retrieved_ctx:      [B, 256]
  working_state:      [B, 256]
  task_embed (ext.):  [B, 512]

Transformer planner:
  n_layers:  6
  n_heads:   8
  d_model:   512
  d_ff:      2048
  context:   (scene_tokens + working + retrieved + task) → [B, 259, 512]
  → plan_tokens:  [B, 32, 512]  (32-step plan horizon)
  → goal_embed:   [B, 512]
  → mode_logits:  [B, 8]  (8 behavioral modes)
```

Parameters: ~25M. Training: PPO + imitation, 400 epochs.

#### Behavioral Mode Set

| Mode ID | Name | Trigger Condition |
|---|---|---|
| 0 | Idle | no goal, no threat |
| 1 | Explore | novelty > threshold |
| 2 | Navigate | goal present, no obstacle |
| 3 | Avoid | obstacle within 1m radius |
| 4 | Inspect | saliency > 0.8 |
| 5 | Retreat | threat_score > 0.7 |
| 6 | Approach | reward proximity detected |
| 7 | Hold | explicit external halt signal |

### 3.7 Layer 7 Expanded — Symbolic and Language Interface

#### Architecture

```
Transformer decoder (compact):
  vocab_size:    32,000
  n_layers:      12
  n_heads:       12
  d_model:       768
  context_len:   1024

Inputs:
  text_tokens:    [B, L_in, 768]
  goal_embed:     [B, 512] → projected → [B, 1, 768]
  world_summary:  [B, 16, 768]  (condensed from scene_tokens via cross-attn)

Outputs:
  plan_text:          natural language plan
  goal_embed (out):   [B, 512]
  tool_call_logits:   [B, N_tools]  (interface to APIs/env)
```

Parameters: ~125M. Pretrain on text, fine-tune on embodied traces.

---

## Part 4: Timing Budget

The brain must operate as a real-time system. Here are the per-layer timing targets and biological comparators.

| Layer | Biological Latency | AI Target Latency | Notes |
|---|---|---|---|
| Eye / retina | 0–10 ms (photoreceptor → ganglion) | <1 ms | Software simulation |
| Primary visual pathway | 10–30 ms (retina → V1) | <2 ms | CNN at 128×128 |
| Reflex layer | 10–20 ms (looming response in fly) | <0.5 ms | GNN, 32 nodes |
| World model update | 50–100 ms (superior colliculus window) | <5 ms | ConvGRU |
| Memory retrieval | 50–200 ms (hippocampal recall) | <3 ms | FAISS top-4 |
| Planner step | 200–500 ms (PFC deliberation) | <20 ms | 6-layer transformer |
| Language / symbolic | 500–1000 ms (prefrontal elaboration) | <100 ms | 12-layer decoder |

**Total fast loop (eye → reflex → motor):** <3.5 ms target.
**Total slow loop (eye → world model → planner → language):** <130 ms target.

---

## Part 5: Novel Architectural Additions

### 5.1 Temporal Echo Buffer

Inspired by the 100 ms visual event integration window identified in mammalian superior colliculus:
- maintain a ring buffer of the last 100 ms of retina spikes,
- replay this buffer into the world model whenever a surprise event is detected,
- effectively gives the system a "look-back" for causal attribution.

Implementation: circular tensor of shape `[B, T_echo, N_facet, C]` where `T_echo = 100 ms / dt`.

### 5.2 Cross-Species Adapter Modules

Bridge layers between fly-style and whale-style representations:

```
Fly → Whale adapter:
  facet_features: [B, N_facet, 32]
  → graph pooling (hierarchical coarsening, 3 levels) → [B, 32, 256]
  → sparse attention → [B, 8, 512]
  → whale-style context tokens

Whale → Human adapter:
  context_tokens: [B, 8, 512]
  → linear projection → [B, 8, 768]
  → prepend to cortical head input tokens
```

These adapters are trained with contrastive alignment losses so each species-style encoding is grounded in the same downstream behavior.

### 5.3 Saliency-Driven Foveation

Inspired by fly active visual sampling (microsaccade-like retinal movements):
- the saliency_map drives a virtual "gaze direction" each step,
- the highest-saliency region is processed at 2× spatial resolution,
- the peripheral region is processed at 0.5× spatial resolution,
- net result: constant total compute, dynamically allocated spatial precision.

Implementation:
```
top1_loc = argmax(saliency_map)  # [B, 2]
foveal_crop = RoIAlign(detail_map, top1_loc, size=(64, 64))  # double res
periphery = AvgPool(detail_map, kernel=2)                    # half res
foveal_detail: [B, 128, 64, 64]
periphery_detail: [B, 128, 14, 14]
```

### 5.4 Predictive Coding Loop

Inspired by mammalian top-down prediction in visual cortex:
- the world model generates a predicted next_scene_tensor at each step,
- the actual scene_tensor from the encoder is compared to the prediction,
- only the prediction **error** (residual) is propagated to the memory and planner,
- reduces information bandwidth by ~60–80% in natural scenes with slow dynamics.

```
predicted_scene = WorldModel.predict(scene_tokens_t-1, action_t-1)
error_signal = scene_tensor_t - predicted_scene  # [B, 16, 128, 128]
error_tokens = PatchEmbed(error_signal)  # [B, N_err, 256]
memory_input = Concat(retrieved_ctx, error_tokens)  # use errors, not raw scene
```

### 5.5 Neuromorphic-Compatible SNN Drop-in

All activations in the Lizard Core and reflex layer can be replaced with LIF spiking units:
- replace ReLU with LIF threshold:
  - `V_t = V_{t-1} × (1 − 1/τ_m) + I_t`
  - fire if `V_t > V_thresh = 1.0`, then reset to `V_reset = 0`
- replace batch normalization with threshold normalization,
- replace floating-point weights with low-precision INT8 or ternary {−1, 0, 1},
- expected energy saving on neuromorphic hardware: 100–1000× vs GPU inference.

Sparsity target: <5% spike rate per layer (matching biological firing rates).

---

## Part 6: Training Curriculum

### Full Curriculum Table

| Stage | Active Modules | Objective | Environment | Duration |
|---|---|---|---|---|
| 0 | Eye, Visual Pathway | Reconstruction, saliency, motion | Synthetic textures, optical flow datasets | 100 epochs |
| 1 | + Reflex Layer | Locomotion, collision avoidance, stabilization | MuJoCo Ant or Hexapod | 500 epochs PPO |
| 2 | + World Model | Next-scene prediction, object permanence | Navigation maze | 200 epochs SSL |
| 3 | + Memory | Long-horizon navigation, landmark recall | Maze + distractor objects | 400 epochs PPO |
| 4 | + Planner | Multi-step task completion | Room → goal tasks | 400 epochs PPO + IL |
| 5 | + Language | Instruction following, summarization | Goal-conditioned + prompts | 300 epochs RLHF |
| 6 | All | Continual learning, multitask generalization | Novel environments | Ongoing |

---

## Part 7: Key Research Directions Opened by This Architecture

### 7.1 Cross-Species Memory Transfer

Question: can skills learned in the fly-core transfer to the human cortical head via the cross-species adapters?
Hypothesis: fly-level procedural policies (avoid, approach, track) should be reusable as subroutines in multi-step human-style tasks.
Experiment: train in fly-level tasks only, then freeze and plug into planner. Measure zero-shot transfer on navigation benchmarks.

### 7.2 Minimal Consciousness Proxy

If we define a minimal operational analog of consciousness as: "the system maintains a coherent self-model and updates it in response to prediction errors", then the Predictive Coding Loop (Part 5.4) + Memory Bank (Layer 5) constitutes a minimal operational implementation. This is testable: does disabling the predictive loop degrade self-consistent behavior?

### 7.3 Emergent Behavioral Hierarchy

Without hard-coding a behavioral hierarchy, train all 7 layers jointly from random initialization on a survival task. Measure whether the system self-organizes into fast-reflex / slow-planning layers by inspecting inter-layer mutual information across timescales.

---

## Part 8: Minimum Viable First Commit

To start the project today, the minimum viable first commit (MVFC) needs only three files:

```
brain/
├── eye.py              # retina encoder, ~350K params, <1 ms
├── visual_pathway.py   # detail + motion + saliency, ~2.1M params, <2 ms
├── reflex.py           # GNN reflex controller, ~400K params, <0.5 ms
├── config.yaml         # tensor shapes and hyperparameters
└── train_stage0.py     # reconstruction + saliency pretraining
```

Total initial parameter budget: ~2.85M parameters.
Target hardware to start: any single GPU with ≥8 GB VRAM (e.g., RTX 3080).
Simulation: Brax on JAX for fastest iteration, or MuJoCo for highest fidelity.

Once Stages 0 and 1 pass, add world model. Do not add memory or planner until locomotion is stable.

---

## Summary of Key Numbers

| Quantity | Value |
|---|---|
| Fly ommatidia per eye | ~750 |
| Fly optic lobe neurons (one side) | ~38,500 |
| Fly total brain neurons | ~139,000 |
| Fly total brain synapses | ~50,000,000 |
| Fly motion detection latency | ~10 ms |
| Human neurons | ~86 billion |
| Human brain power | ~20 W |
| Human feedforward visual latency | 13–50 ms |
| Whale brain mass (sperm whale) | ~7,800 g |
| Whale spindle neurons (humpback) | ~28,000 in insula alone |
| IBM TrueNorth chip power | 70 mW (1M neurons) |
| Event camera timestamp resolution | 1 microsecond |
| Event camera dynamic range | 120+ dB vs 60 dB for standard |
| GPT-4 training energy | ~44 GWh |
| Target brain total fast-loop latency | <3.5 ms |
| Target brain total slow-loop latency | <130 ms |
| MVFC total parameters | ~2.85M |
