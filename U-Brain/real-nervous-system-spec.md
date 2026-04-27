# Real Nervous System Scans: Deep Technical Data, Math & AI Blueprint

---

## Preface

Yes. Nervous systems have been scanned. Not just brains — peripheral nerves, autonomic networks, cardiac neural plexuses, and spinal tracts. The data is real, public, and enormous. Below is every specification, formula, scan dataset, and engineering translation needed to build an AI brain and nervous system grounded in actual biological scan data.

---

# PART I: WHAT HAS BEEN SCANNED — THE COMPLETE DATASET INVENTORY

## 1.1 Electron Microscopy Connectomes (Nanometer-Scale)

EM connectomics slices tissue into 20–40 nm sections, images each with an electron beam at 4 nm per pixel, and computationally reconstructs 3D neuron and synapse geometry.

### H01 — Human Cerebral Cortex (Harvard + Google, 2024)

| Property | Value |
|---|---|
| Species | Human (Homo sapiens) |
| Region | Temporal lobe cerebral cortex |
| Volume | 1 mm³ |
| EM voxel resolution | **4 nm × 4 nm × 30 nm** |
| Dataset size | **1.4 petabytes** |
| Total cells | ~57,000 |
| Neurons | ~50,000 |
| Synapses | ~150 million (est. 182 million total) |
| Excitatory synapses | ~111.6 million (61.2%) |
| Inhibitory synapses | ~70.7 million (38.8%) |
| Blood vessels | 230 mm total inside volume |
| Notable finding | Axons with up to **50 synapses on a single segment** |
| Public URL | h01-release.storage.googleapis.com |

A full human cortex (500 cm³) at the same resolution would require approximately:

$$1.4 \text{ PB} \times 500{,}000 \text{ mm}^3 = 700{,}000 \text{ PB} = 700 \text{ exabytes}$$

This is approximately equal to all data ever created by humanity as of 2023.

---

### MICrONS — Mouse Visual Cortex Functional Connectome (IARPA/Allen Institute, 2025)

| Property | Value |
|---|---|
| Species | Mus musculus (mouse) |
| Brain regions | V1, LM, AL, RL visual areas |
| Volume | ~1 mm³ |
| Dataset size | **1.6 petabytes** |
| Total cells | **~200,000** |
| Total neurons (structural EM) | **~120,000** |
| Neurons with Ca²⁺ functional recordings | **~75,000** |
| Synapses (automated detection) | **523 million** |
| Synapse density | 523 synapse/μm³ (in active cortex) |
| Unique feature | Only dataset linking anatomy + physiology at this scale |
| Public URL | microns-explorer.org/cortical-mm3 |

The MICrONS team built a **digital twin** of the imaged mouse — a simulation that reproduces in vivo calcium imaging responses from the structural connectome alone. This is the closest existing proof that a scanned biological nervous system can be fully simulated computationally.

---

### FlyWire — Complete Adult Drosophila Brain (Princeton, 2024)

| Property | Value |
|---|---|
| Species | Drosophila melanogaster |
| Completeness | **100% of adult brain** |
| Neurons | **139,255** |
| Synapses | **~54.5 million** |
| Intrinsic brain neurons | ~85% of total |
| Neuron length range | 0.2 mm to 20 mm |
| Neuron volume range | 16 μm³ to 3,000+ μm³ |
| Excitatory fraction | ~70% |
| Inhibitory fraction | ~30% |
| Public URL | flywire.ai / Codex |

FlyWire is the only **complete** whole-brain connectome ever produced for any adult animal with a complex nervous system. Every neuron is mapped, typed, and annotated.

---

### Brainstem Connectome Database (Rat)

| Property | Value |
|---|---|
| Species | Rattus norvegicus |
| Region | Entire brainstem |
| Data type | Directed, weighted connectivity matrix |
| Sources | Meta-study of tract-tracing publications |
| Reliability metric | Observation score O computed per connection |
| Use | Simulate reflex arcs, autonomic loops, reticular formation |

---

## 1.2 MRI Connectomes (Millimeter-Scale)

MRI cannot resolve single neurons but resolves white matter fiber tracts and functional coupling between cortical regions.

### Human Connectome Project (HCP) — WU-Minn Consortium

| Property | Value |
|---|---|
| Subjects | 1,200 healthy young adults (ages 22–35) |
| Modalities | dMRI, resting-state fMRI, task fMRI, MEG, behavioral battery |
| 3T dMRI voxel size | 1.25 mm isotropic |
| 7T fMRI voxel size | 1.0 mm isotropic |
| Dense connectome matrix (3T) | ~45,000 × 45,000 elements |
| Dense connectome matrix (2 mm) | >90,000 × 90,000 elements |
| Major white matter tracts resolved | 72 tracts (HCP tractography atlas) |
| Crossing fiber populations resolved per voxel | Up to 6 |
| MEG sensor count | 508 channels at 2,034 Hz |
| fMRI temporal resolution (multiband) | 0.72 seconds |
| Data per subject | ~10 GB |
| Public URL | db.humanconnectome.org |

### Connectome 2.0 (MGH/Martinos Center, installed 2023)

| Property | Value |
|---|---|
| Gradient strength | **300 mT/m** (10× standard 3T) |
| Achievable dMRI resolution in vivo | ~250 μm isotropic |
| Project | NIH BRAIN Initiative LINC, $23.5M, 5 years |
| Goal | Resolve individual axon bundles in the living human brain |

---

## 1.3 Peripheral and Autonomic Nervous System Scans

### Cardiac Sympathetic Nervous System (UCF + Thomas Jefferson, 2021–2023)

| Property | Value |
|---|---|
| Organ | Whole heart (atria + ventricles) |
| Technique | KESM (Knife-Edge Scanning Microscope) + immunostaining + 3D digital reconstruction |
| Section thickness | 5 μm per section |
| Sections per heart | 1,400–2,580 |
| Resolution | Single cell and single axon visible |
| Structures mapped | Sympathetic ganglia, postganglionic fibers, intrinsic cardiac neurons |
| This is | First ever complete 3D digital topographic map of cardiac sympathetic NS |
| Software | Tissue Mapper + MBF Bioscience tools |
| Use | Blueprint for arrhythmia therapy targeting |

### Peripheral Nervous System Atlas (USC Irimia Lab / spinal cord)

| Property | Value |
|---|---|
| Methods | diffusion MRI + structural MRI + functional MRI |
| Atlas type | Stereotactic, deformable, population-based 3D |
| Coverage | Full spinal cord C1–S5 + dorsal root ganglia + major peripheral nerves |
| Tool | SCT (Spinal Cord Toolbox), open source, Python |

---

# PART II: PERIPHERAL NERVE FIBER COMPLETE DATA

## 2.1 Full Fiber Classification (from Ultrastructural EM + NCV Studies)

| Class | Axon Diameter (μm) | Conduction Velocity (m/s) | Myelination | Efferent Function | Afferent Function |
|---|---|---|---|---|---|
| Aα | 12–20 | 60–120 | Heavy | α-motor: extrafusal muscle | Ia: muscle spindle primary; Ib: Golgi tendon organ |
| Aβ | 6–12 | 25–70 | Medium | — | Mechanoreceptors: touch, vibration, pressure, joint |
| Aγ | 3–8 | 15–30 | Medium | γ-motor: intrafusal muscle | — |
| Aδ | 1–5 | 5–30 | Light | — | First pain; cold; crude touch |
| B | 1–3 | 3–15 | Light | Autonomic preganglionic | — |
| C | 0.2–1.5 | 0.5–2 | None (unmyelinated) | Sympathetic postganglionic | Second pain; warmth; nociception |

---

## 2.2 Conduction Velocity Equations (Full Physics)

### Unmyelinated Axons (Type C)

The space constant λ governs how far a voltage perturbation propagates before decaying to 1/e:

$$\lambda = \sqrt{ \frac{R_m \cdot d}{4 R_i} }$$

where:
- $\lambda$ = space constant (m)
- $R_m$ = specific membrane resistance (Ω·cm²) — typical value: 2,000–10,000 Ω·cm²
- $R_i$ = axoplasm resistivity (Ω·cm) — typical value: 100–200 Ω·cm
- $d$ = axon diameter (cm)

Since λ ∝ √d, conduction velocity for unmyelinated axons scales as:

$$v_C \approx 2.5 \sqrt{D} \quad \text{m/s, D in μm}$$

Example — C fiber, D = 0.8 μm:

$$v = 2.5 \times \sqrt{0.8} = 2.5 \times 0.894 = 2.24 \; \text{m/s}$$

At the hand, located 0.8 m from the spinal cord, latency for C fiber pain:

$$t_{latency} = \frac{0.8 \; \text{m}}{2.24 \; \text{m/s}} = 357 \; \text{ms}$$

This is why burning pain is felt roughly 0.3–0.5 seconds after injury — that is real biological C fiber latency.

---

### Myelinated Axons (Types Aα, Aβ, Aγ, Aδ, B)

Myelin dramatically increases membrane resistance at internodal segments, forcing
signal to jump between Nodes of Ranvier (saltatory conduction). This switches
the velocity scaling from √D to linear in D:

$$v_{A\alpha} = 5.7 \times D \quad \text{m/s}$$

$$v_{A\beta/\gamma} = 4.6 \times D \quad \text{m/s}$$

where D is outer fiber diameter in μm (including myelin sheath).

Internodal distance scales with diameter:

$$L_{internode} \approx 100 \times D \quad \text{(μm, D in μm)}$$

For an Aα fiber with D = 16 μm:
- Velocity: $v = 5.7 \times 16 = 91.2$ m/s
- Internodal distance: $L = 100 \times 16 = 1,600$ μm = 1.6 mm
- Latency to hand (0.8 m): $t = (0.8/91.2) \times 1000 = 8.8$ ms

This matches the clinical NCV (nerve conduction velocity) measurement for the human median nerve: ~9–12 ms to wrist from elbow.

---

### Myelin Sheath Thickness Equation (from EM Ultrastructure)

$$m = 0.103 \times s - 0.26 \quad \text{(μm, valid for s = 4–20 μm)}$$

For large fibers (s = 20–50 μm):

$$m \approx 0.032 \times s + 1.11 \quad \text{(μm)}$$

where s = axon perimeter (μm).

Optimal g-ratio (axon diameter / total fiber diameter):

$$g = \frac{d_{axon}}{D_{fiber}} \approx 0.6 \text{ to } 0.7$$

At g = 0.6, conduction velocity per unit nerve cross-section is maximized.
Human cortical white matter: mean g-ratio ≈ 0.65 (from EM).

---

## 2.3 Major Peripheral Nerve Statistics

| Nerve | Total Fibers | Dominant Types | Notes |
|---|---|---|---|
| Sciatic nerve | ~800,000 total | Aα, Aβ, Aδ, C | Largest PNS nerve |
| Median nerve | ~53,000 (18K myelinated + 35K unmyelinated) | Aα, Aβ, C | Hand sensation + motor |
| Sural nerve (reference) | ~1,074 myelinated fibers | Aβ, Aδ | Thin sensory branch |
| Optic nerve | ~1,200,000 ganglion axons | Aα fast, small | Vision output from retina |
| Vagus nerve (CN X) | ~100,000 fibers; ~80% afferent | Aδ, B, C | Gut-brain axis |
| Phrenic nerve | ~800 myelinated fibers | Aα, Aγ | Diaphragm motor control |
| All spinal roots combined | ~1.3 million myelinated axons | Mixed | 31 pairs × ~20K each |
| Total PNS myelinated fibers | ~6–7 million (est.) | Mixed | All peripheral nerves |
| Total PNS unmyelinated C fibers | ~2 billion (est.) | C | Pain + ANS |

---

## 2.4 Spinal Cord Architecture

| Feature | Value |
|---|---|
| Length | ~45 cm (C1 to S1) |
| Diameter | 1.0–1.5 cm |
| Spinal segments | 31: 8 cervical, 12 thoracic, 5 lumbar, 5 sacral, 1 coccygeal |
| Gray matter neurons | ~13.5 million |
| Corticospinal tract (CST) fibers | ~1,000,000 |
| Dorsal columns (fasciculus gracilis + cuneatus) | ~1,000,000 |
| Spinothalamic tract | ~10,000–30,000 |
| Axon diameter range in pyramidal tract | 0.04–9.48 μm |
| Mean pyramidal tract axon diameter | 0.91 μm |
| Myelination fraction in pyramidal tract | **~99%** |
| Fraction of pyramidal tract axons < 1 μm | ~52% |
| Maximum myelinated fiber diameter (human) | ~20 μm |

---

# PART III: THE HODGKIN-HUXLEY MODEL — FULL EQUATIONS

These equations describe exactly how real biological neurons fire.
They were derived empirically from squid giant axon voltage-clamp data
and are the gold standard for nervous system simulation.

## 3.1 Membrane Voltage Equation

$$C_m \frac{dV}{dt} = -\bar{g}_{Na} m^3 h (V - E_{Na}) - \bar{g}_K n^4 (V - E_K) - \bar{g}_L (V - E_L) + I_{ext}$$

Constants from Hodgkin & Huxley (1952), calibrated to 6.3°C squid axon:

| Symbol | Value | Units |
|---|---|---|
| $C_m$ | 1.0 | μF/cm² |
| $\bar{g}_{Na}$ | 120.0 | mS/cm² |
| $\bar{g}_K$ | 36.0 | mS/cm² |
| $\bar{g}_L$ | 0.3 | mS/cm² |
| $E_{Na}$ | +55.0 | mV |
| $E_K$ | −77.0 | mV |
| $E_L$ | −54.4 | mV |

## 3.2 Gating Variable Dynamics

$$\frac{dm}{dt} = \alpha_m(V)(1-m) - \beta_m(V)m$$

$$\frac{dh}{dt} = \alpha_h(V)(1-h) - \beta_h(V)h$$

$$\frac{dn}{dt} = \alpha_n(V)(1-n) - \beta_n(V)n$$

Rate functions (V in mV, rates in ms⁻¹):

$$\alpha_m(V) = \frac{0.1(V+40)}{1 - e^{-(V+40)/10}}, \quad \beta_m(V) = 4 e^{-(V+65)/18}$$

$$\alpha_h(V) = 0.07 \, e^{-(V+65)/20}, \quad \beta_h(V) = \frac{1}{1 + e^{-(V+35)/10}}$$

$$\alpha_n(V) = \frac{0.01(V+55)}{1 - e^{-(V+55)/10}}, \quad \beta_n(V) = 0.125 \, e^{-(V+65)/80}$$

## 3.3 Action Potential Parameters

| Parameter | Value |
|---|---|
| Resting membrane potential | −65 mV |
| Threshold for firing | ~−55 mV |
| Peak action potential | +40 mV |
| Action potential amplitude | ~105 mV |
| Action potential duration | ~1 ms |
| Absolute refractory period | ~1–2 ms |
| Relative refractory period | ~2–4 ms |
| Threshold current density (squid) | ~7.2 μA/cm² |
| Max physiological firing rate | ~200–400 Hz |
| Temperature correction (Q₁₀ = 3) | Multiply rates by $3^{(T-6.3)/10}$ |

At 37°C (human body temperature), Q₁₀ scaling factor:

$$Q = 3^{(37-6.3)/10} = 3^{3.07} \approx 30.5$$

So α and β rates are ~30× faster in human neurons than the original squid (6.3°C) measurements.

---

# PART IV: THE CABLE EQUATION

## 4.1 Full Propagation Equation

For signal spread along a cylindrical axon in space and time:

$$\frac{\partial V}{\partial t} = \frac{d}{4 R_i C_m} \frac{\partial^2 V}{\partial x^2} - \frac{V - V_{rest}}{\tau_m} + \frac{I_{ion}}{C_m}$$

## 4.2 Time Constant and Space Constant

$$\tau_m = R_m C_m$$

$$\lambda = \sqrt{\frac{R_m \cdot d}{4 R_i}}$$

For a 10 μm myelinated axon ($d = 10^{-3}$ cm, $R_m = 2000$ Ω·cm², $R_i = 100$ Ω·cm):

$$\lambda = \sqrt{\frac{2000 \times 10^{-3}}{4 \times 100}} = \sqrt{\frac{2}{400}} = \sqrt{0.005} = 0.0707 \; \text{cm} = 707 \; \mu\text{m}$$

$$\tau_m = 2000 \times 10^{-6} = 2 \; \text{ms}$$

Meaning: an input to this axon decays to 37% amplitude within 707 μm of space and 2 ms of time.

---

# PART V: STDP — HOW SYNAPSES ACTUALLY LEARN

$$\Delta w = \begin{cases} A_+ \cdot e^{-|\Delta t| / \tau_+} & \text{if } \Delta t > 0 \text{ (pre before post — LTP)} \\ -A_- \cdot e^{-|\Delta t| / \tau_-} & \text{if } \Delta t < 0 \text{ (post before pre — LTD)} \end{cases}$$

Parameters from hippocampal CA3→CA1 synapse measurements:

| Parameter | Value |
|---|---|
| $A_+$ (LTP amplitude) | 0.005 |
| $A_-$ (LTD amplitude) | 0.005 |
| $\tau_+$ (LTP window) | 20 ms |
| $\tau_-$ (LTD window) | 20 ms |
| Causal learning window | ±20 ms |

If pre-synaptic spike precedes post-synaptic spike by < 20 ms: synapse strengthens (this is Hebb's rule in exact form).
If post fires before pre: synapse weakens (anti-causal depression).

---

# PART VI: COMPLETE REFERENCE NUMBERS

## 6.1 Central Nervous System Counts

| Structure | Neurons | Synapses |
|---|---|---|
| Cerebral cortex | ~16 billion | ~128 trillion |
| Cerebellum | ~69 billion (95% granule cells) | — |
| Brainstem | ~100 million | — |
| Hippocampus | ~30 million | — |
| Thalamus | ~5 million | — |
| Striatum (basal ganglia) | ~110 million | — |
| Spinal cord (gray matter) | ~13.5 million | — |
| **Total CNS** | **~86 billion** | **~100–500 trillion** |

Cortical neuron density: ~20,000 neurons/mm³ (range 10,000–50,000 by area).
H01 all cell types (neurons + glia): ~57,000 cells/mm³.

## 6.2 Total Brain Fiber Length

| Structure | Total Fiber Length |
|---|---|
| Neocortex (short-range) | ~220,000 km |
| Cerebellum (parallel fibers) | ~300,000 km |
| Long-range white matter tracts | ~170,000 km |
| **Total brain** | **~850,000 km** |

850,000 km = 2.2× Earth–Moon distance. Every human brain contains enough axonal wiring to circle Earth approximately 21 times.

## 6.3 All Scan Datasets (Public Access)

| Dataset | Species | Neurons | Synapses | Size | URL |
|---|---|---|---|---|---|
| FlyWire | Fly | 139,255 | 54.5M | ~600 TB | flywire.ai |
| MICrONS mm³ | Mouse | 120,000 (structural) | 523M | 1.6 PB | microns-explorer.org |
| H01 | Human | ~50,000 | 150M | 1.4 PB | h01-release.storage.googleapis.com |
| HCP (MRI) | Human | — (tract-level) | — | ~10 GB/subject | db.humanconnectome.org |
| Cardiac SNS 3D | Rat/Human | Single-cell cardiac | — | ~200 GB | iScience/Cell Press |
| Allen Brain Atlas | Mouse | Gene expr + MRI | — | Multiple TB | brain-map.org |

## 6.4 Biophysical Constants for Simulation

| Constant | Symbol | Value | Units |
|---|---|---|---|
| Specific membrane capacitance | $C_m$ | 1.0 | μF/cm² |
| Specific membrane resistance | $R_m$ | 2,000–10,000 | Ω·cm² |
| Axoplasm resistivity | $R_i$ | 100–200 | Ω·cm |
| Sodium reversal potential | $E_{Na}$ | +50 to +60 | mV |
| Potassium reversal potential | $E_K$ | −77 to −90 | mV |
| Resting membrane potential | $V_{rest}$ | −65 to −70 | mV |
| Action potential threshold | $V_{thresh}$ | −50 to −55 | mV |
| Na max conductance | $\bar{g}_{Na}$ | 120 | mS/cm² |
| K max conductance | $\bar{g}_K$ | 36 | mS/cm² |
| Optimal g-ratio | g | 0.6–0.7 | dimensionless |
| Internodal distance/diameter | L/D | ~100 | μm/μm |
| STDP LTP time constant | $\tau_+$ | 20 | ms |
| STDP LTD time constant | $\tau_-$ | 20 | ms |
| Human body temperature | T | 37 | °C |
| Q₁₀ ion channel scaling | — | 3.0 | dimensionless |
| Q₁₀ scaling at 37°C | — | ~30.5 | dimensionless |
