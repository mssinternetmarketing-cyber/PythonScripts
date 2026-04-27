# Fly Compound-Eye Vision Integration and Coherent Reconstruction Spec

## Purpose

Define a visual front-end for the hybrid brain project that preserves the useful properties of fly-style compound vision while producing a coherent, brain-compatible world representation for downstream AI modules.

## Core Design Decision

Do **not** replace fly-style fragmented / multi-facet vision with a naive single-camera image stream at the brain boundary.

Instead, implement a **dual-path visual system**:

1. **Facet-native path**
   - Preserves ommatidial / multi-view sampling, fast motion sensitivity, wide field awareness, and noise-tolerant event structure.
2. **Coherent reconstruction path**
   - Converts fragmented multi-facet observations into a stable unified scene representation for planning, memory, and explainability.

This preserves the strengths of compound vision without forcing higher layers to reason directly over fragmented sensory geometry.

## Biological Motivation

- Fly eyes are compound: many ommatidia each sample a narrow direction, functioning more like distributed local sensors than a single lens image.
- This is not merely "bad low-resolution vision"; it is highly optimized for motion detection, rapid threat response, panoramic coverage, and optic-flow based control.
- Recent work suggests flies also achieve better-than-expected effective resolution through dynamic retinal/photreceptor microsaccade-like sampling and stereo mechanisms.

## System Requirement

The visual subsystem must output **both**:

- a **facet-domain representation** for low-latency sensorimotor policies, and
- a **coherent latent scene representation** for integrative cognition.

The coherent representation is required for:
- global planning,
- memory formation,
- multimodal fusion,
- human-readable visualization,
- map-building,
- long-horizon task execution.

## Visual Architecture

### 1. Raw Facet Sensor Layer

Represent the eye as a spherical or hemispherical array of facet sensors.

Per facet fields:
- `direction`: unit vector in head coordinates
- `fov_deg`: angular acceptance cone
- `spectral_channels`: luminance, color, UV/IR optional
- `temporal_signal`: intensity or event delta over time
- `confidence`: sensor reliability

Suggested data tensor:

`facet_input: [B, T, N_facet, C_raw]`

Where:
- `B` = batch
- `T` = short temporal window
- `N_facet` = number of virtual ommatidia
- `C_raw` = raw channels

Recommended starting point:
- `N_facet = 512 to 2048`
- `T = 4 to 16`
- `C_raw = 4 to 8`

### 2. Facet-Native Motion Path

Purpose:
- feed the lizard-core / fly-core with biologically aligned motion and threat cues.

Operations:
- local temporal differencing
- neighboring facet contrast gradients
- radial expansion/contraction detectors
- rotational optic-flow detectors
- looming detectors
- horizon / stabilization cues

Output tensor:

`facet_motion_embed: [B, N_facet, D_facet]`

Recommended:
- `D_facet = 16 to 64`

This path should be optimized for:
- latency
- robustness under noise
- sparse event sensitivity
- threat detection

### 3. Coherent Reconstruction Path

Purpose:
- reconstruct a stable egocentric scene representation from fragmented observations.

This is the critical bridge layer.

Pipeline:

1. **Facet geometry projection**
   - Project each facet observation into a shared retinotopic or spherical coordinate frame.
2. **Temporal accumulation**
   - Fuse observations over a short time window using head motion / body motion / inertial compensation.
3. **Confidence-weighted fusion**
   - Resolve overlaps using per-facet confidence, motion consistency, and view-angle priors.
4. **Latent scene reconstruction**
   - Infer dense scene features from sparse multi-facet samples.
5. **Scene stabilization**
   - Produce a coherent representation aligned to egocentric forward-facing coordinates.

Output options:

- **Option A: Egocentric image-like tensor**
  - `scene_tensor: [B, C_scene, H, W]`
- **Option B: BEV / occupancy-style tensor**
  - `scene_map: [B, C_map, H_map, W_map]`
- **Option C: tokenized scene latent**
  - `scene_tokens: [B, N_token, D_token]`

Recommended combined output:
- image-like tensor for visualization and convolutional processing
- tokenized latent for transformer/global-integrator use

Suggested initial dimensions:
- `scene_tensor = [B, 8, 128, 128]`
- `scene_tokens = [B, 256, 256]`

## Recommended Reconstruction Models

### Minimal viable model

- geometric projector
- temporal fusion GRU / ConvGRU
- shallow U-Net or CNN decoder

### Better model

- spherical transformer or graph attention over facet nodes
- inertial/head-pose compensated temporal fusion
- latent diffusion-free deterministic scene decoder

### Best research path

- dual-branch model:
  - graph neural encoder over facet graph
  - retinotopic decoder into coherent scene map
- train jointly with self-supervised prediction and control losses

## Do Not Force a Single Raw Visualization Too Early

Do not collapse the facet stream immediately into RGB.

That would discard the highest-value advantages of fly-style vision:
- fast temporal coding
- directional redundancy
- panoramic awareness
- motion-first salience
- robustness to blur and partial occlusion

Instead:
- keep **facet-native features** for control,
- generate **coherent latent scene maps** for planning,
- derive optional **human-view visualization** only as a debug / interpretability layer.

## Three Output Levels Required

### Level 1: Reflex view
For lizard core.

- low resolution
- event / motion dominated
- panoramic
- ultra-fast

### Level 2: Coherent egocentric view
For world modeling and memory.

- stabilized
- fused across facets and time
- compact but spatially coherent

### Level 3: Human-readable debug view
For developers.

- rendered pseudo-image
- overlays confidence, motion vectors, salient objects, and uncertainty

## Filtering Strategy

To convert fragmented compound vision into a coherent representation without destroying useful information, apply the following filters in order:

1. **Facet normalization**
   - calibrate per-facet brightness, gain, and baseline noise
2. **Temporal denoising**
   - remove uncorrelated flicker while preserving motion transients
3. **Geometric registration**
   - project facet rays into shared coordinates
4. **Motion compensation**
   - correct for head/body motion using IMU and pose estimates
5. **Confidence masking**
   - downweight low-confidence or saturated facets
6. **Spatial interpolation / learned inpainting**
   - fill gaps between facet samples
7. **Latent compression**
   - compress into scene tokens for the global integrator

## Noise Policy

Treat compound-eye fragmentation as a **feature**, not just a defect.

Useful AI leverage from fragmented vision:
- natural ensemble sensing
- graceful degradation under sensor failure
- strong motion salience
- redundancy across overlapping directions
- better resilience to adversarial single-pixel corruption
- event-rich representation for low-power control

The system should therefore preserve:
- directional multiplicity
- sparse event spikes
- temporal changes

And only fuse them at a higher abstraction level.

## Interface Contract

### Inputs to Lizard Core

- `facet_motion_embed`
- optional low-rank panoramic tensor
- optional looming / threat scalar channels

### Inputs to Global Integrator

- `scene_tokens`
- `scene_confidence_summary`
- `saliency_tokens`

### Inputs to Cortical Head

- compact scene summary tokens
- task-conditioned attended scene tokens
- optional symbolic objects / landmarks extracted downstream

## Training Objectives

Use a multi-objective loss.

### Reconstruction losses
- temporal consistency loss
- geometric reprojection loss
- contrastive multi-view consistency loss
- confidence-weighted reconstruction loss

### Control losses
- task reward from downstream RL
- looming detection accuracy
- heading stabilization reward
- collision avoidance reward

### Representation losses
- latent sparsity
- token diversity
- predictive next-scene loss
- object permanence / persistence loss

## Benchmark Requirements

Evaluate against these conditions:
- low light
- motion blur
- sensor dropout
- partial occlusion
- rapid ego-motion
- cluttered scenes
- adversarial pixel noise

Measure:
- collision rate
- threat response latency
- navigation success
- map consistency
- object persistence accuracy
- reconstruction stability
- energy / compute cost

## Minimum Viable Implementation

### Version 0
- virtual compound eye sampler over standard camera frames or simulator rays
- facet graph encoder
- simple retinotopic projection
- ConvGRU temporal fusion
- 128x128 coherent scene tensor output
- feed coherent tensor to planner and facet-motion stream to reflex controller

### Version 1
- stereo compound eyes
- event-camera optional branch
- IMU-guided stabilization
- scene-token transformer bridge

### Version 2
- multimodal compound eye:
  - RGB
  - event vision
  - depth/LIDAR
  - IR
- uncertainty-aware world model
- active gaze / virtual microsaccade policy

## High-Value Research Additions

### A. Virtual microsaccades
Introduce small learned oscillatory sampling shifts across facet directions to mimic the evidence that flies improve effective resolution through dynamic sampling.

### B. Saliency-first routing
Let only high-salience motion/object regions be promoted to coherent reconstruction at full fidelity.

### C. Predictive filling
Use the world model to fill unseen regions from prior state when the instantaneous compound-eye sampling is sparse.

### D. Multi-view consensus
Treat overlapping facet observations as a built-in sensor ensemble and compute consensus features instead of naïve averages.

## Hard Requirements

- Preserve a native facet-domain stream.
- Produce a coherent unified scene representation.
- Do not require raw RGB as the only brain input.
- Keep geometry explicit.
- Make reconstruction temporally stabilized.
- Support future multimodal eyes.
- Expose a human-readable debug visualization.

## Recommended Initial Tensor Spec

- `facet_input`: `[B, 8, 1024, 6]`
- `facet_motion_embed`: `[B, 1024, 32]`
- `scene_tensor`: `[B, 8, 128, 128]`
- `scene_tokens`: `[B, 256, 256]`
- `global_context`: `[B, 512]`

## Build Order

1. Simulate compound-eye sampling from a normal camera or simulator.
2. Build facet graph adjacency from angular proximity.
3. Implement motion-native branch for reflex control.
4. Implement coherent reconstruction branch.
5. Add temporal stabilization and IMU compensation.
6. Add scene-token bridge to the global integrator.
7. Add developer debug renderer.
8. Run ablations:
   - coherent-only
   - facet-only
   - dual-path

## Decision

Yes, fly vision being fragmented / multi-facet is useful for AI.

The correct approach is **not** to remove that property, but to architect a **dual-representation vision system** where:
- the fragmented compound-eye stream remains available for fast embodied intelligence, and
- a learned reconstruction stack converts it into a coherent single scene representation for higher cognition.
