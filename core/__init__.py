#!/usr/bin/env python3
"""
core/__init__.py — MOS Gen-11 Core Package Registry
Authority Tier: 0 (no side effects — import routing only)

All organs are registered here for clean imports:
    from core.mos_context import get_context
    from core.mos_safety import get_safety
    from core.mos_knowledge import get_knowledge
    from core.mos_model_runner import get_engine

Organs are lazy-loaded to prevent circular import issues.
The registry below documents what's available without importing everything.
"""

__version__ = "11.0.0"
__author__ = "Kevin Monette + COSMIC-GEMMA"

# ═══════════════════════════════════════════════════════════════════════════════
# ORGAN REGISTRY — What exists and where to find it
# ═══════════════════════════════════════════════════════════════════════════════
#
# Tier 0 — Foundation (import first, no dependencies on other core modules)
#   config/__init__.py       → cfg, paths, peig_score, SystemMode, chmod_helper
#   config/init_db.py        → initialize_sovereign_lattice, get_db, audit_log
#
# Tier 1 — Safety & Ethics (depends only on config)
#   core/mos_safety.py       → get_safety, RaftConsensus
#   core/mos_ethics.py       → evaluate_action, flourishing_score, sacred_safety_check
#
# Tier 2 — Context & Knowledge (depends on config + init_db)
#   core/mos_context.py      → get_context, ContextManager
#   core/mos_knowledge.py    → get_knowledge, KnowledgeEngine
#   core/mos_notifications.py→ get_notifications, NotificationEngine
#
# Tier 3 — Intelligence (depends on Tiers 0-2)
#   core/mos_model_runner.py → get_engine, CognitiveEngine
#   core/mos_evolution.py    → get_evolution, EvolutionEngine
#   core/mos_training.py     → get_training, TrainingEngine
#
# Tier 4 — Infrastructure (depends on Tiers 0-3)
#   core/mos_daemon.py       → Daemon, run_daemon, health_check
#   core/mos_dispatch.py     → (coming) message queue
#   core/mos_vram.py         → (coming) VRAM guardian
#
# Tier 5 — Data Pipeline (depends on Tiers 0-2)
#   core/mos_harvester.py    → (coming) video/audio transcription
#   core/mos_merger.py       → (coming) OCR + data merging
#   core/mos_compressor.py   → (coming) media compression
#
# Tier 6 — Bug Bounty (depends on Tiers 0-3)
#   core/mos_hunter.py       → (coming) hunting pipeline
#   core/mos_reporter.py     → (coming) report drafting
#   core/mos_scope.py        → (coming) scope validation
#
# Tier 7 — Topology & Physics (depends on Tiers 0-2)
#   core/mos_nodes.py        → (coming) node identities
#   core/mos_topology.py     → (coming) lattice topology
#   core/mos_physics.py      → (coming) quantum simulation
#   core/mos_encoder.py      → (coming) neural encoder
#   core/mos_decoder.py      → (coming) neural decoder
#
# Tier 8 — Evolution & Learning
#   core/mos_resonance.py    → (coming)
#   core/mos_trigger.py      → (coming)
#   core/mos_salience.py     → (coming)
#
# ═══════════════════════════════════════════════════════════════════════════════

# Convenience re-exports for the most common singletons.
# These are lazy — the actual module only loads when you access the function.

def get_context():
    """Get the global ContextManager."""
    from core.mos_context import get_context as _gc
    return _gc()

def get_safety(love_score: float = 0.85):
    """Get the global RaftConsensus safety engine."""
    from core.mos_safety import get_safety as _gs
    return _gs(love_score)

def get_knowledge():
    """Get the global KnowledgeEngine."""
    from core.mos_knowledge import get_knowledge as _gk
    return _gk()

def get_engine(model_name: str = "cosmic-gemma:latest"):
    """Get the global CognitiveEngine (Ollama bridge)."""
    from core.mos_model_runner import get_engine as _ge
    return _ge(model_name)

def get_evolution():
    """Get the global EvolutionEngine."""
    from core.mos_evolution import get_evolution as _gev
    return _gev()

def get_training():
    """Get the global TrainingEngine."""
    from core.mos_training import get_training as _gt
    return _gt()

def get_notifications():
    """Get the global NotificationEngine."""
    from core.mos_notifications import get_notifications as _gn
    return _gn()
