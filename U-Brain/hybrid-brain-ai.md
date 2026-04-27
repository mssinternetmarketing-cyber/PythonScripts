# Hybrid Multi-Species Brain Architecture for AI Integration

## 1. Project Scope and Objectives

- Design a **hybrid brain-inspired controller** that combines:
  - Fly-scale "lizard core" (full/partial connectome–constrained GNN/spiking net).
  - Whale-inspired global integration (sparse, long-range attention and memory).
  - Human-inspired cortical head (symbolic reasoning, planning, language/goals).
- Target use cases:
  - Embodied agents (sim or real robots) with low-latency survival skills plus high-level cognition.
  - Energy-efficient controllers deployable on neuromorphic / hybrid analog–digital hardware.
- Constraints:
  - No biological tissue in the loop (pure software to start; hardware later).
  - Modular design: each layer replaceable without breaking global contract.

## 2. System-Level Architecture

Top-level modules:

1. **Lizard Core (Fly Layer)**
   - Implementation: connectome-constrained GNN or SNN based on fly motifs.
   - Role: fast sensorimotor control, reflexes, local habits.
2. **Global Integrator (Whale Layer)**
   - Implementation: sparse graph-attention / transformer over module embeddings.
   - Role: long-range temporal/context integration and multi-module coordination.
3. **Cortical Head (Human Layer)**
   - Implementation: transformer / RNN stack with hierarchical control.
   - Role: symbolic reasoning, planning, goal decomposition, external AI interface.
4. **Embodiment + Environment Interface**
   - Body model (sim) or robot API with sensors/actuators.
   - Bidirectional bridge between physical state and Lizard Core inputs/outputs.

High-level data flow (single step):

1. Sensors → preprocessing → Lizard Core.
2. Lizard Core → local action proposal + internal state embedding.
3. Embeddings from Lizard Core modules → Global Integrator.
4. Global Integrator → context vector(s) → Cortical Head.
5. Cortical Head + external goals → control commands / high-level policy.
6. Commands → Global Integrator & Lizard Core → final motor outputs.

## 3. Lizard Core (Fly Layer)

### 3.1 Functional Role

- Provide **low-latency, robust control**:
  - Collision avoidance, gait, simple navigation, escape responses.
  - Short-term sensorimotor memory (e.g., optic flow integration, path integration).
- Serve as an **always-on survival layer** that can operate even if higher layers are offline.

### 3.2 Model Type and Topology

- Model types:
  - Option A: Spiking Neural Network (SNN) with LIF/GLIF neurons.
  - Option B: Graph Neural Network (GNN) with continuous-time updates.
- Graph structure:
  - Nodes: neuron clusters / microcircuits (not single neurons for tractability).
  - Edges: directed synaptic connections with typed weights (excitatory/inhibitory; modulatory tags).
- Suggested scales (tunable):
  - 1–5k nodes (microcircuits).
  - Average in-degree 20–100.
  - Time resolution: 1–5 ms steps (sim), aggregated to 10–20 ms control cycles.

### 3.3 IO Specification

- Inputs (vector/tensor per control step):
  - Vision: downsampled camera/optic flow (e.g., [B, C, H, W] → projected into ~64–256-dim feature vectors per eye/hemisphere).
  - Proprioception: joint angles, velocities, contact sensors.
  - Internal state: basic homeostatic signals (battery, temperature, etc.).
- Outputs:
  - Motor primitives: continuous commands (joint torques/velocities) or discrete action set (gait pattern indices).
  - Internal embedding: fixed-size latent vector(s) representing current fly-core state for the Global Integrator (e.g., 128–512 dims per module group).

### 3.4 Training / Adaptation

- Baseline initialization:
  - Hard-code a stabilizing controller (PID-like) or import existing locomotion policies and distill into the Lizard Core.
- Learning modes:
  - Local plasticity rules (Hebbian/STDP-like) for fine-tuning reflex arcs.
  - RL fine-tuning using reward shaping (survival, stability, minimal energy).

## 4. Global Integrator (Whale Layer)

### 4.1 Functional Role

- Provide **global, long-range context**:
  - Maintain memory over seconds–minutes.
  - Integrate multisensory and multi-module information.
  - Coordinate multiple Lizard Core modules and sub-controllers.

### 4.2 Model Type and Topology

- Core model:
  - Sparse Transformer or Graph Attention Network (GAT) over module embeddings.
- Tokens / nodes:
  - Lizard Core module embeddings.
  - Optional extra tokens for environment summaries (e.g., map cells, task states).
  - Optional "global state" token for integrative memory.
- Attention structure:
  - Sparse long-range connectivity inspired by large-brain connectivity:
    - Distance- or type-based attention masks.
    - Recurrent attention over time (e.g., Transformer-XL/State-Space-like memory).

### 4.3 IO Specification

- Inputs:
  - Sequence of recent Lizard Core embeddings (window of last N steps).
  - Optional high-level task/goal embeddings from Cortical Head.
- Outputs:
  - Updated context embeddings for each module.
  - One or more global context vectors (used by Cortical Head and fed back to Lizard Core).

### 4.4 Training / Adaptation

- Supervision sources:
  - RL signals at episodic timescales (task success/failure).
  - Self-supervised prediction (next-state, contrastive forecasting).
- Training regime:
  - Joint training with Lizard Core using RL or imitation.
  - Optional separate pretraining as a predictive world-model over Lizard Core states.

## 5. Cortical Head (Human Layer)

### 5.1 Functional Role

- Serve as **symbolic and meta-control layer**:
  - Interpret goals (text, structured commands, or reward signals).
  - Plan over longer horizons.
  - Interface with external AI systems (LLMs, knowledge bases).

### 5.2 Model Type and Topology

- Baseline:
  - Transformer encoder–decoder or decoder-only model.
- Inputs:
  - Textual commands / prompts.
  - Encoded state from Global Integrator (context vectors).
  - Optional log of recent actions/observations.
- Outputs:
  - High-level action plans (sequence of skill calls / subgoals).
  - Adjustments to reward shaping and mode switches for lower layers.

### 5.3 Control API

- Downward interface (to Global Integrator and Lizard Core):
  - `set_goal(goal_embedding)`
  - `set_mode(mode_id)` (e.g., exploration, exploitation, cautious, aggressive).
  - `override_action(action)` (rare, emergency-only).
- Upward interface (to external users/agents):
  - `explain_state()` → textual summary of current internal state and recent decisions.
  - `propose_plan(task_spec)` → long-horizon action plan.

### 5.4 Training

- Pretrain on:
  - Text-based tasks, planning datasets (optionally LLM-in-the-loop distillation).
- Fine-tune on:
  - Task-specific embodied rollouts (using RL, IL, or RLAIF-style feedback).

## 6. Embodiment and Environment

### 6.1 Embodiment Abstraction

- Define a **Body API**:
  - `observe()` → sensor dictionary (vision, proprioception, audio, etc.).
  - `act(action_vector)` → applies low-level motor commands.
  - `reset(env_config)` → resets environment and body state.

### 6.2 Simulation Targets

- Phase 1:
  - Sim-only (e.g., MuJoCo, Isaac Gym, Brax) with a single quadruped or hexapod body.
- Phase 2:
  - Multi-body scenarios and more complex environments.
- Mapping:
  - Sensors → Lizard Core inputs via minimal preprocessing (e.g., CNN or shallow encoder).
  - Lizard Core outputs → Body API actions.

## 7. Training Regimes (End-to-End)

### 7.1 Stage 0: Baseline Stabilization

- Train Lizard Core to provide stable locomotion and collision avoidance.
- Keep Global Integrator and Cortical Head disabled or in passive observation.

### 7.2 Stage 1: Global Integrator Pretraining

- Collect trajectories from Lizard Core + baseline policies.
- Train Global Integrator to predict future module states and environment summaries.

### 7.3 Stage 2: Joint RL / Control

- Activate Global Integrator in control loop.
- Train Lizard Core + Global Integrator jointly on RL tasks (navigation, foraging, etc.).

### 7.4 Stage 3: Cortical Head Integration

- Pretrain Cortical Head (text/planning) separately.
- Fine-tune Cortical Head in closed loop:
  - It produces high-level goals and plans.
  - Lower layers execute and provide feedback.

### 7.5 Stage 4: Continual Learning

- Introduce non-stationary tasks and environments.
- Enable local plasticity in Lizard Core and Global Integrator for lifelong adaptation.

## 8. Implementation Stack

- **Languages/Frameworks**:
  - Python + PyTorch or JAX.
- **Core Components**:
  - Custom GNN/SNN engine for Lizard Core.
  - Transformer / GAT implementation for Global Integrator.
  - Standard transformer stack (or LLM integration) for Cortical Head.
- **Infrastructure**:
  - Vectorized simulation environment (GPU/TPU-friendly).
  - Checkpointing for each module.
  - Config-driven architecture definitions (YAML/JSON).

## 9. Evaluation Criteria

- Lizard Core:
  - Latency, stability, energy usage, robustness to sensor noise.
- Global Integrator:
  - Improvement in task performance vs. no-integrator baseline.
  - Long-horizon prediction accuracy.
- Cortical Head:
  - Planning success rate, sample efficiency, interpretability of plans.
- System-level:
  - Task benchmarks (navigation, manipulation, multi-goal missions).
  - Ablation studies: remove/disable modules to quantify contributions.

## 10. Initial Milestones

1. Minimal Lizard Core controlling a simple simulated body with basic locomotion.
2. Global Integrator that improves long-horizon navigation compared to Lizard Core alone.
3. Cortical Head that can accept textual goals and orchestrate lower layers for multi-step tasks.
4. End-to-end training pipeline with logging, evaluation, and reproducible configs.
