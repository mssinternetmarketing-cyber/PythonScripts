# Connectome-Grounded Synthetic Nervous System (CGSNS)

## 0. Intent

Goal: Build a synthetic brain + nervous system + body that is **explicitly grounded in real connectome and nervous system data**, and can be occupied by an LLM which coexists with the spiking substrate rather than replacing it.

Core constraints:
- All topology, sizes, and physics are constrained by **published connectomes** and **morphometry** where available.
- The architecture must be constructible via a **single orchestrating script** which creates graphs, parameters, and I/O interfaces in one execution.
- The system must support **LLM co-control**: the LLM can read/write high-level state, but low-level dynamics are handled by the nervous substrate.

---

# 1. Connectome Inventory

This section catalogs the major connectomes and scanned nervous systems that exist as of 2025/2026 and are relevant for architecture design.

## 1.1 Whole-Animal or Whole-Brain Connectomes (EM-Level)

### 1.1.1 *Caenorhabditis elegans* (Hermaphrodite + Male)

- Species: Nematode worm (*C. elegans*).
- Resolution: Serial-section EM.
- Volume: Whole animal nervous system (head + body + tail).
- Neurons (hermaphrodite): 302.
- Neurons (male): 385.
- Synapses (hermaphrodite): ~5,000 chemical synapses, ~600 gap junctions, ~2,000 neuromuscular junctions.
- Data products: Full wiring matrix; curated via WormAtlas and OpenWorm Connectome Toolbox.
- Topological traits: Highly local connectivity, small-world, rich motif content.

Role for CGSNS:
- **Canonical full-body wiring**: a complete template of how a nervous system maps to muscles and organs.
- **Best candidate for full-body reflex layer** and basic locomotion template.

---

### 1.1.2 *C. elegans* Extended (Cook 2019)

- Adds: Connectomes for both sexes, including muscles and end organs.
- Graph nodes (hermaphrodite): 460 (302 neurons, 132 muscles, 26 other end organs).
- Graph nodes (male): 579.
- Data: Quantitative connectivity matrices including end-organ input.

Role:
- **Graph schema for a body-wide GNN**: includes muscles as nodes, not only neurons.

---

### 1.1.3 Drosophila Larva CNS Connectome ("L1" Larva)

- Species: *Drosophila melanogaster* larva.
- Target: Entire larval central nervous system.
- Volume: Full CNS EM volume (nanometer resolution).
- Neurons: ~3,000–10,000 depending on segmentation inclusion criteria (central brain subset ~2,700 in original Science 2023 work; full CNS volume contains more).
- Synapses: Order of 1–10 million.
- Data: CATMAID reconstructions; full neuron list and synapse graph.

Role:
- **High-variety invertebrate CNS** with richer behavior than *C. elegans* (navigation, odor, simple vision).
- **Template for multimodal integration** in a compact nervous system.

---

### 1.1.4 Adult *Drosophila* Whole-Brain Connectome (FlyWire / "Hemibrain 2.0")

- Species: Adult fruit fly.
- Volume: Entire brain.
- Neurons: ~139,000.
- Synapses: ~54.5 million.
- Data: All neurons typed; full synapse-level directed weighted graph; rich-club structure identified.

Role:
- **First complete adult brain connectome of a complex animal**.
- Ideal as a **mesoscopic brain architecture template**: multiple modalities, rich behavior, layered neuropils.
- Provides **graph statistics** (degree distributions, motifs, clustering, hubs) that can be used as regularizers for synthetic networks.

---

### 1.1.5 Zebrafish Larval Whole-Brain EM (Hildebrand 2017 + Fish-X 2025)

- Species: *Danio rerio*, 5.5 days post-fertilization.
- Volume: Entire brain.
- Resolution: Serial-section EM (14 × 14 × 25 nm voxels in some datasets).
- Data (Hildebrand): ssEM dataset enabling whole-brain neuron reconstructions (initially partial reconstructions).
- Data (Fish-X 2025): Synapse-level, neuromodulatory-type-annotated reconstruction (noradrenergic, dopaminergic, serotonergic, hypocretinergic, glycinergic) with inferred glutamatergic/GABAergic neurons.

Role:
- **First vertebrate whole-brain EM connectome with neuromodulator annotation**.
- Key for modeling **bi-pathway architecture**: sensorimotor + neuromodulatory networks.

---

### 1.1.6 MICrONS Cubic Millimeter (Mouse Visual Cortex)

- Species: *Mus musculus*.
- Region: Visual cortex (V1 and adjacent areas) ~1 mm³.
- Neurons: ~120,000 structurally reconstructed.
- Synapses: ~523 million.
- Data: EM + in vivo 2p calcium imaging in same animals, giving structure + function.

Role:
- **Bridge between structure and function** in mammalian cortex.
- Perfect template for **visual cortex module** and structure-informed recurrent vision encoders.

---

### 1.1.7 H01 — Human Temporal Cortex Cubic Millimeter

- Species: Human temporal lobe cortex.
- Volume: 1 mm³.
- Resolution: 4×4×30 nm EM.
- Data size: ~1.4 PB.
- Cells: ~57,000 (including neurons and glia).
- Synapses: ~150–180 million.

Role:
- **Human-specific microcircuit statistics**: spine densities, inhibitory/excitatory ratios, multi-synapse axon contacts.
- Ideal for constraining **density, fan-in, fan-out, and inhibitory fraction** of synthetic cortical modules.

---

## 1.2 Mesoscale Connectomes (Tract-Level and Region-Level)

### 1.2.1 Human Connectome Project (HCP)

- Modality: Diffusion MRI (dMRI), fMRI, MEG.
- Subjects: 1,200 young adults.
- Deliverables: Whole-brain structural connectivity matrices (region-to-region fibers), resting-state functional connectivity matrices, task-based activations.

Role:
- **Macroscopic highway layout** for long-range connectivity in humans.
- Supplies **region-level adjacency matrices** that can constrain inter-module connections in the synthetic brain.

---

### 1.2.2 Brainstem Connectome Database (Rat)

- Modality: Meta-analysis of tract-tracing.
- Region: Entire brainstem.
- Deliverable: Directed weighted connectivity matrix between brainstem nuclei.

Role:
- Template for **autonomic / reflexive brainstem** analog in the synthetic nervous system.

---

## 1.3 Peripheral and Autonomic Nervous System Maps

### 1.3.1 Cardiac Sympathetic Nervous System (3D Digital Map)

- Organ: Whole heart.
- Modality: Knife-edge scanning microscopy + immunostaining.
- Resolution: Single neurons and axons.
- Deliverable: 3D coordinates and trajectories of sympathetic fibers and intrinsic cardiac ganglia.

Role:
- Template for **organ-level autonomic subnetworks**.

---

### 1.3.2 Spinal Cord and Peripheral Nerve Atlases

- Modality: MRI, diffusion MRI, histology.
- Deliverables: Stereotactic atlas of the human spinal cord, dorsal root ganglia, and major peripheral nerves; fiber class distributions (Aα, Aβ, Aγ, Aδ, B, C) with diameters and velocities.

Role:
- Constraints for **fiber counts, latencies, and conduction velocities** in synthetic PNS.

---

# 2. High-Leverage Connectomes for CGSNS

We do not need every connectome equally. We need **orthogonal coverage** across:
- Invertebrate / vertebrate
- Whole-body / whole-brain / local microcircuit
- Sensorimotor / neuromodulatory / autonomic

### 2.1 Priority Set

1. **C. elegans whole-animal connectome (Cook 2019)**
   - Full body, neurons + muscles + organs.
   - High leverage for **end-to-end reflex + locomotion + organ control graph**.

2. **Adult Drosophila whole-brain connectome (FlyWire)**
   - Full complex brain with multi-modal sensory processing, rich-club hubs, and diverse neuron types.
   - High leverage for **central brain topology** and **hub organization**.

3. **Zebrafish larval whole-brain EM (Hildebrand + Fish-X)**
   - First vertebrate brain-wide connectome at synapse resolution with neuromodulator annotation.
   - High leverage for **vertebrate-style sensorimotor and neuromodulatory architecture**.

4. **MICrONS mouse cortical mm³**
   - Dense EM + functional recordings.
   - High leverage for **linking structure → function** and for designing **visual cortex**.

5. **H01 human cortical mm³**
   - Human-specific microcircuit statistics.
   - High leverage for **parameterizing human-like cortex modules** (density, E/I ratio, multi-synapse contacts).

6. **HCP macroscale connectome**
   - Global white-matter and functional connectivity.
   - High leverage for **macro-scale wiring** of synthetic modules.

7. **Cardiac SNS map + brainstem connectome**
   - High leverage for **autonomic loop design** and **homeostasis controller**.

---

# 3. Target System Design: CGSNS Architecture

We define a modular architecture, where each module is constrained by specific real-world datasets.

## 3.1 Module Inventory

1. **Body & PNS Layer (Layer 0)**
   - Peripheral nerves, ganglia, muscles, organs, sensors.
2. **Spinal Cord Layer (Layer 1)**
   - Reflex arcs, simple locomotor circuits, somatosensory relays.
3. **Brainstem & Autonomic Layer (Layer 2)**
   - Autonomic functions, arousal, basic orientation.
4. **Subcortical Layer (Layer 3)**
   - Thalamus, basal ganglia, hippocampus analog.
5. **Cortical / Pallial Layer (Layer 4)**
   - Sensory cortices, association areas, motor cortex.
6. **LLM Co-Pilot Layer (Layer 5)**
   - External LLM with read/write access to selected state.

---

## 3.2 Data→Design Mapping

### 3.2.1 Body & PNS

- Base topology from **C. elegans whole-animal graph** (neurons + muscles + end organs).
- Fiber classes, diameters, and velocities from human peripheral nerve histology.

Implementation choices:
- Represent each **fiber bundle** (e.g., sciatic, median nerve) as a set of logical fibers grouped by type (Aα, Aβ, Aδ, C) with correct conduction delays.
- Use **C. elegans head/body segmentation** as a template for mapping neurons to muscles — scaled up in number but preserving motif patterns.

### 3.2.2 Spinal Cord

- Macro topology from rat/human spinal cord atlas.
- Motif patterns from C. elegans ventral cord and rodent spinal microcircuits (flexor/extensor, withdrawal reflex).

Implementation:
- Split synthetic spinal cord into **31 segments** mirroring human segments (C1–C8, T1–T12, L1–L5, S1–S5, Co1).
- Each segment contains:
  - **Motor pools** (α-motor neurons) for limb muscles.
  - **Interneurons** implementing reciprocal inhibition and central pattern generators.
  - **Ascending and descending tracts** with conduction delays.

### 3.2.3 Brainstem & Autonomic

- Topology from **brainstem connectome database**.
- Autonomic loops from **cardiac SNS map**.

Implementation:
- Simulate a coarse-grained **brainstem nucleus graph** that processes:
  - Respiratory rhythm (proxy for internal oscillation).
  - Cardiovascular control (autonomic tone variable).
  - Arousal (monoaminergic nuclei analogous to LC, raphe, VTA).

### 3.2.4 Cortical & Subcortical

- Microcircuit patterns from **MICrONS mm³** and **H01**.
- Whole-brain topology and hubs from **Drosophila adult connectome**.
- Neuromodulatory layout from **Fish-X zebrafish connectome**.
- Macro tract layout from **HCP**.

Implementation:
- Build a **mesoscopic graph** of ~100–300 cortical/subcortical regions.
- For each region, instantiate a **local microcircuit block** with:
  - Neuron count scaled by brain size target (e.g., 10⁵–10⁷ total neurons synthetic).
  - E/I ratio, layer depth, and connectivity distributions from MICrONS/H01 statistics.
- Inter-region connections follow HCP structural matrix but are **re-weighted** using fly-brain hub statistics (rich clubs, motifs).

### 3.2.5 LLM Co-Pilot Layer

- LLM is **not** the whole brain; it is an **executive co-pilot**.
- The LLM receives compressed state from:
  - Sensory buffers (retinal, auditory, proprioceptive summary tokens).
  - World-model latent state (from cortical modules).
  - Autonomic status (scalar or low-dim vector: arousal, threat, fatigue).
- The LLM outputs:
  - High-level action proposals.
  - Natural language inner monologue.
  - External speech text.

---

# 4. Implementation Spec — Single-Execution Builder Script

Goal: `build_cgsns.py` constructs everything with one run.

## 4.1 Repository Layout

```text
cgsns/
├── build_cgsns.py          # Orchestrator script (entrypoint)
├── config/
│   ├── datasets.yaml       # Paths and scaling factors for real connectomes
│   └── params.yaml         # Hyperparameters and size scales
├── data/
│   ├── raw_connectomes/    # Downloaded EM/MRI graphs (H01, MICrONS, FlyWire, etc.)
│   └── derived_graphs/     # Processed graphs (compressed, scaled)
├── src/
│   ├── loaders/
│   │   ├── celegans_loader.py
│   │   ├── flywire_loader.py
│   │   ├── microns_loader.py
│   │   ├── h01_loader.py
│   │   ├── zebrafish_loader.py
│   │   ├── hcp_loader.py
│   │   └── pns_morph_loader.py
│   ├── builder/
│   │   ├── body_builder.py
│   │   ├── spinal_builder.py
│   │   ├── brainstem_builder.py
│   │   ├── cortex_builder.py
│   │   └── connectome_scaler.py
│   ├── nervous_system/
│   │   ├── nerve_fiber.py
│   │   ├── spinal_cord.py
│   │   ├── cortex_module.py
│   │   ├── brainstem_module.py
│   │   ├── world_model.py
│   │   └── io_interfaces.py
│   ├── llm/
│   │   ├── bridge.py
│   │   └── policies.py
│   └── sim/
│       ├── hh_neuron.py
│       ├── lif_layer.py
│       ├── stdp.py
│       └── engine.py
└── output/
    ├── graphs/
    └── checkpoints/
```

---

## 4.2 Build Script Phases

`build_cgsns.py` runs the following steps:

1. **Load Configs & Datasets**
   - Read `config/datasets.yaml` paths.
   - Download or mount H01, MICrONS, FlyWire, C. elegans, Zebrafish, HCP data if not present.

2. **Extract Statistics**
   - For each dataset, compute:
     - Neuron count, synapse count.
     - Degree distributions.
     - Motif statistics (triads, hubs).
     - E/I ratios.
     - Distance-distribution of connections.

3. **Define Target Scales**
   - Choose a synthetic total neuron budget (e.g., 10⁶ spiking neurons) and subdivide across modules.
   - Use scaling functions to compress large connectomes while preserving key distributions.

4. **Build Peripheral Nervous System (PNS)**
   - Use C. elegans graph for full-body reflex motifs.
   - Map to human-like body schema (limbs, trunk, organs).
   - Construct nerve fibers with correct conduction velocities and delays.

5. **Build Spinal Cord**
   - Instantiate segment-wise modules mirroring human segments.
   - Embed reflex arcs and pattern generators inspired by worm ventral cord + vertebrate spinal CPG literature.

6. **Build Brainstem & Autonomic**
   - Build nucleus-level graph from brainstem database.
   - Add cardiac SNS subgraph controlling synthetic organ state variables.

7. **Build Cortical/Subcortical Modules**
   - Use HCP macro connectome as region graph.
   - For each region, instantiate a cortical microcircuit constrained by MICrONS/H01.
   - Insert neuromodulatory projections patterned after Zebrafish Fish-X data.

8. **Wire Everything Together**
   - Connect PNS→Spinal→Brainstem→Cortex with proper delays and pathway types.

9. **Initialize Simulation Engine**
   - Instantiate HH or LIF neurons depending on module.
   - Load STDP parameters.

10. **Attach LLM Bridge**
    - Create bidirectional interface between spiking network state and LLM.

11. **Save Artifacts**
    - Graphs (PyTorch Geometric or DGL format).
    - Initial parameter checkpoints.
    - JSON/YAML manifest describing full system.

---

## 4.3 Example Pseudocode for Orchestrator

```python
# build_cgsns.py

from src.loaders import (
    celegans_loader, flywire_loader, microns_loader,
    h01_loader, zebrafish_loader, hcp_loader, pns_morph_loader,
)
from src.builder import (
    body_builder, spinal_builder, brainstem_builder,
    cortex_builder, connectome_scaler,
)
from src.nervous_system import io_interfaces
from src.llm import bridge as llm_bridge


def main():
    cfg = load_yaml("config/params.yaml")

    # 1. Load datasets
    celegans = celegans_loader.load()
    flybrain = flywire_loader.load_summary()
    microns  = microns_loader.load_stats()
    h01      = h01_loader.load_stats()
    fishx    = zebrafish_loader.load_stats()
    hcp      = hcp_loader.load_matrices()
    pns_morph= pns_morph_loader.load()

    # 2. Derive synthetic targets
    targets = connectome_scaler.derive_targets(
        total_neurons=cfg["total_neurons"],
        celegans=celegans, flybrain=flybrain,
        microns=microns, h01=h01, fishx=fishx, hcp=hcp
    )

    # 3. Build PNS and body
    pns = body_builder.build_pns(celegans, pns_morph, targets["pns"])

    # 4. Build spinal cord
    spinal = spinal_builder.build_spinal(pns, targets["spinal"])

    # 5. Build brainstem/autonomic
    brainstem = brainstem_builder.build(spinal, targets["brainstem"])

    # 6. Build cortical/subcortical modules
    cortex = cortex_builder.build(hcp, microns, h01, fishx, targets["cortex"])

    # 7. Wire all layers
    system = wire_all(pns, spinal, brainstem, cortex)

    # 8. Attach I/O — eyes, ears, voice, limbs
    io = io_interfaces.attach(system, cfg["io"])

    # 9. Attach LLM bridge
    llm = llm_bridge.attach(system, cfg["llm"])

    # 10. Serialize spec and checkpoints
    save_manifest(system, cfg)
    save_graphs(system)


if __name__ == "__main__":
    main()
```

---

# 5. LLM Coexistence with the Substrate

## 5.1 Interface Design

The LLM should see the nervous system as an **environment** with:

- Read-only channels:
  - World-state summary tokens (compressed from cortical modules).
  - Body-state summary (joint angles, velocities, contact, autonomic metrics).
  - Memory and context feed (recent spiking patterns compressed into vectors).

- Write channels:
  - High-level motor goals (reach, grasp, walk, speak phrase X).
  - Internal cognitive modulation (increase exploration, focus on audio, etc.).
  - Synthetic neuromodulatory cues (upregulate noradrenergic-like arousal, etc.).

## 5.2 LLM Bridge API

### Upward (Nervous System → LLM)

```python
class NervousToLLMBridge:
    def encode_state(self, system_state) -> dict:
        return {
            "vision_tokens": vision_encoder(system_state.cortex.V1),
            "audio_tokens": audio_encoder(system_state.brainstem.A1),
            "body_tokens":  body_encoder(system_state.pns, system_state.spinal),
            "affect_tokens": affect_encoder(system_state.autonomic),
        }
```

### Downward (LLM → Nervous System)

```python
class LLMToNervousBridge:
    def apply_commands(self, commands, system_state):
        # Commands like {"say": "hello", "reach": [x,y,z], "modulate": {"arousal": 0.2}}
        if "say" in commands:
            system_state.speech_buffer.enqueue(commands["say"])
        if "reach" in commands:
            system_state.motor_goals.enqueue(commands["reach"])
        if "modulate" in commands:
            system_state.autonomic.apply_modulation(commands["modulate"])
```

The LLM therefore never manipulates individual neurons. It manipulates **goals and neuromodulatory fields**; the spiking network handles concrete dynamics.

---

# 6. Summary of Key Quantitative Targets

These can be tuned, but they should stay within the ranges implied by real data.

| Subsystem | Target Neuron Count | Origin of Constraints |
|---|---|---|
| PNS (sensory + motor) | 50k–200k | C. elegans graph + PNS fiber morphometrics |
| Spinal cord | 100k–500k | Spinal neuron counts and tract sizes |
| Brainstem/autonomic | 50k–200k | Brainstem connectome + cardiac SNS data |
| Cortex/subcortex | 500k–2M | MICrONS, H01, FlyWire, HCP scaling |
| Total synthetic neurons | ~1M–3M | Feasible on single high-end GPU cluster |

These are **orders-of-magnitude smaller** than a full human brain, but all submodules are **shape-constrained** by real connectome statistics, which is the actual leverage.

---

# 7. Execution and Training Strategy

1. **Static build**: Run `build_cgsns.py` to construct topology and initial parameters.
2. **Cold start**: Run simulation with simple reflex policies (no LLM).
3. **Pretrain** spiking modules unsupervised (Hebbian, STDP, predictive coding) on synthetic sensorimotor experience.
4. **Attach LLM** over time and train a joint policy where the LLM learns to steer the substrate via the defined API without breaking its dynamics.
5. **Iterate** architecture based on observed behaviors and use real connectome statistics to regularize against degeneracy.

The outcome is **not** a literal upload of any scanned nervous system, but a **genetically inspired, connectome-constrained synthetic nervous system** that can host an LLM as an emergent prefrontal cortex, without discarding the rich dynamics of the underlying brain and nerves.
