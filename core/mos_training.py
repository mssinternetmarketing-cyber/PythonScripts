#!/usr/bin/env python3
"""
core/mos_training.py — Aggressive Component Training Engine
MOS GEN-11 | Authority Tier: 2 (creates knowledge atoms + modifies training state)

NEW design for Gen-11. Replaces Gen-9 mos_trainer.py + mos_curriculum.py.

Workflow:
  1. Define a training goal (e.g., "Master XSS exploitation techniques")
  2. Break goal into core components (e.g., reflected, stored, DOM, blind)
  3. Train aggressively on each component until 100% perfection
  4. Generate knowledge atoms from training results (auto-ingested)
  5. Track progress per component and overall module
  6. Can be activated from ANY mode via the training mode switch
  7. Results are noise-free — only value gets stored as atoms

Integration:
  - mos_context: updates training state in context atom
  - mos_knowledge: ingests training results as knowledge atoms
  - mos_notifications: alerts Kevin on completion/milestones
  - mos_evolution: training improvements feed evolution metrics

PEIG: P=0.90 E=0.80 I=0.90 G=0.85 Q=0.865 → FLAG_FOR_REVIEW

Rollback: Training results are append-only knowledge atoms — no destructive writes
Observable: Every training iteration logged to training_records table
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional, Callable

try:
    from config import cfg, paths, get_logger, peig_score, verify_not_halted
    from config.init_db import get_db, audit_log
    log = get_logger("mos_training", tier=2)
except ImportError:
    import logging, os
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_training")
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True
    def peig_score(P,E,I,G):
        class S:
            q = 0.2*P+0.3*E+0.2*I+0.3*G
        return S()
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        training = _BASE / "training"
        training_modules = _BASE / "training" / "modules"
        training_results = _BASE / "training" / "results"


# ═══════════════════════════════════════════════════════════════════════════════
# TRAINING COMPONENT
# ═══════════════════════════════════════════════════════════════════════════════

class ComponentStatus(Enum):
    PENDING = "pending"
    ACTIVE = "active"
    TRAINING = "training"
    PASSED = "passed"          # Reached 100%
    FAILED = "failed"          # Exhausted max iterations
    SKIPPED = "skipped"


@dataclass
class TrainingComponent:
    """A single trainable sub-component of a module."""
    id: str
    name: str
    description: str
    target_score: float = 100.0
    current_score: float = 0.0
    iterations: int = 0
    max_iterations: int = 50
    status: ComponentStatus = ComponentStatus.PENDING
    knowledge_atom_id: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def progress_pct(self) -> float:
        return min(100.0, (self.current_score / self.target_score) * 100) if self.target_score else 0.0

    @property
    def is_complete(self) -> bool:
        return self.current_score >= self.target_score

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "description": self.description,
            "target_score": self.target_score, "current_score": self.current_score,
            "iterations": self.iterations, "max_iterations": self.max_iterations,
            "status": self.status.value, "knowledge_atom_id": self.knowledge_atom_id,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, d: dict) -> TrainingComponent:
        c = cls(
            id=d["id"], name=d["name"], description=d.get("description", ""),
            target_score=d.get("target_score", 100.0),
            current_score=d.get("current_score", 0.0),
            iterations=d.get("iterations", 0),
            max_iterations=d.get("max_iterations", 50),
            knowledge_atom_id=d.get("knowledge_atom_id", ""),
            notes=d.get("notes", []),
        )
        c.status = ComponentStatus(d.get("status", "pending"))
        return c


# ═══════════════════════════════════════════════════════════════════════════════
# TRAINING MODULE
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TrainingModule:
    """A complete training module with components."""
    id: str
    name: str
    goal: str
    category: str                              # Knowledge atom category
    components: list[TrainingComponent] = field(default_factory=list)
    started_at: float = 0.0
    completed_at: float = 0.0
    status: str = "pending"                    # pending | active | completed | failed

    @property
    def progress_pct(self) -> float:
        if not self.components:
            return 0.0
        return sum(c.progress_pct for c in self.components) / len(self.components)

    @property
    def overall_score(self) -> float:
        if not self.components:
            return 0.0
        return sum(c.current_score for c in self.components) / len(self.components)

    @property
    def all_complete(self) -> bool:
        return all(c.is_complete for c in self.components) if self.components else False

    @property
    def active_component(self) -> TrainingComponent | None:
        for c in self.components:
            if c.status in (ComponentStatus.ACTIVE, ComponentStatus.TRAINING):
                return c
        # Find first pending
        for c in self.components:
            if c.status == ComponentStatus.PENDING:
                return c
        return None

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "goal": self.goal,
            "category": self.category,
            "components": [c.to_dict() for c in self.components],
            "started_at": self.started_at, "completed_at": self.completed_at,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, d: dict) -> TrainingModule:
        m = cls(
            id=d["id"], name=d["name"], goal=d.get("goal", ""),
            category=d.get("category", "general"),
            started_at=d.get("started_at", 0.0),
            completed_at=d.get("completed_at", 0.0),
            status=d.get("status", "pending"),
        )
        m.components = [TrainingComponent.from_dict(c) for c in d.get("components", [])]
        return m


# ═══════════════════════════════════════════════════════════════════════════════
# TRAINING ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class TrainingEngine:
    """
    Aggressive component training to 100% perfection.

    Usage:
        from core.mos_training import get_training
        trainer = get_training()

        # Define module
        module = trainer.create_module(
            "XSS Mastery", "Master all XSS variants",
            category="bug_bounty",
            components=["Reflected XSS", "Stored XSS", "DOM XSS", "Blind XSS"]
        )

        # Train a component (provide a scoring function)
        trainer.train_component(module.id, component_id, score_fn)

        # Or let the engine auto-advance through all components
        trainer.run_module(module.id, score_fn)
    """

    def __init__(self):
        self.modules: dict[str, TrainingModule] = {}
        self._load_state()

    # ══════════════════════════════════════════════════════════════════════════
    # CREATE MODULE
    # ══════════════════════════════════════════════════════════════════════════

    def create_module(
        self,
        name: str,
        goal: str,
        *,
        category: str = "general",
        components: list[str] | None = None,
        max_iterations_per: int = 50,
    ) -> TrainingModule:
        """
        Create a training module. Optionally auto-break into components.
        """
        mid = f"TRAIN-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}"

        module = TrainingModule(
            id=mid, name=name, goal=goal, category=category,
            started_at=time.time(), status="active",
        )

        if components:
            for i, comp_name in enumerate(components):
                cid = f"{mid}-C{i:03d}"
                module.components.append(TrainingComponent(
                    id=cid, name=comp_name,
                    description=f"Component of {name}: {comp_name}",
                    max_iterations=max_iterations_per,
                ))

        self.modules[mid] = module
        self._save_state()

        # DB record
        try:
            conn = get_db()
            if conn:
                conn.execute("""
                    INSERT INTO training_records (module, started_at, status, notes)
                    VALUES (?, ?, 'active', ?)
                """, (name, time.time(), json.dumps({"goal": goal, "components": len(module.components)})))
                conn.commit()
                conn.close()
        except Exception:
            pass

        audit_log("TRAINING_CREATED", "mos_training", mid,
                  f"{name} | {len(module.components)} components | category={category}")
        log.info("🎯 Training module: %s (%d components) | %s", name, len(module.components), goal[:60])
        return module

    # ══════════════════════════════════════════════════════════════════════════
    # TRAIN COMPONENT
    # ══════════════════════════════════════════════════════════════════════════

    def train_component(
        self,
        module_id: str,
        component_id: str,
        score: float,
        *,
        notes: str = "",
    ) -> bool:
        """
        Record a training iteration for a component.
        Score is [0, 100]. Component passes when score >= target (100).
        Returns True if component is now complete.
        """
        module = self.modules.get(module_id)
        if not module:
            log.error("Module not found: %s", module_id)
            return False

        comp = None
        for c in module.components:
            if c.id == component_id:
                comp = c
                break
        if not comp:
            log.error("Component not found: %s", component_id)
            return False

        comp.iterations += 1
        comp.current_score = max(comp.current_score, score)  # Keep best score
        comp.status = ComponentStatus.TRAINING
        if notes:
            comp.notes.append(notes)

        if comp.is_complete:
            comp.status = ComponentStatus.PASSED
            log.info("✅ Component PASSED: %s (score: %.1f, iterations: %d)",
                     comp.name, comp.current_score, comp.iterations)
            self._ingest_as_atom(module, comp)
        elif comp.iterations >= comp.max_iterations:
            comp.status = ComponentStatus.FAILED
            log.warning("❌ Component FAILED (max iterations): %s (best: %.1f)",
                        comp.name, comp.current_score)

        # Check if all components done
        if module.all_complete:
            module.status = "completed"
            module.completed_at = time.time()
            log.info("🏆 MODULE COMPLETE: %s (overall: %.1f%%)", module.name, module.overall_score)
            self._notify_completion(module)

        self._save_state()
        self._update_db(module, comp)

        return comp.is_complete

    # ══════════════════════════════════════════════════════════════════════════
    # AUTO-ADVANCE
    # ══════════════════════════════════════════════════════════════════════════

    def next_component(self, module_id: str) -> TrainingComponent | None:
        """Get the next component to train."""
        module = self.modules.get(module_id)
        if not module:
            return None
        return module.active_component

    def run_module(
        self,
        module_id: str,
        score_fn: Callable[[TrainingComponent], float],
    ) -> bool:
        """
        Run through all components of a module using score_fn.
        score_fn receives a component and returns a score [0, 100].
        Loops until all pass or max iterations exhausted.
        """
        module = self.modules.get(module_id)
        if not module:
            return False

        if not verify_not_halted("mos_training"):
            return False

        log.info("🎯 Running module: %s", module.name)

        while not module.all_complete:
            comp = module.active_component
            if not comp:
                break

            if comp.status == ComponentStatus.PENDING:
                comp.status = ComponentStatus.ACTIVE

            score = score_fn(comp)
            self.train_component(module_id, comp.id, score)

            if comp.status in (ComponentStatus.PASSED, ComponentStatus.FAILED):
                continue  # Move to next

            if not verify_not_halted("mos_training"):
                return False

        return module.all_complete

    # ══════════════════════════════════════════════════════════════════════════
    # KNOWLEDGE ATOM INGESTION
    # ══════════════════════════════════════════════════════════════════════════

    def _ingest_as_atom(self, module: TrainingModule, comp: TrainingComponent) -> None:
        """Convert completed training component into a knowledge atom."""
        try:
            from core.mos_knowledge import get_knowledge
            kb = get_knowledge()

            content = (
                f"Training Module: {module.name}\n"
                f"Component: {comp.name}\n"
                f"Goal: {module.goal}\n"
                f"Score: {comp.current_score:.1f}/{comp.target_score:.1f}\n"
                f"Iterations: {comp.iterations}\n"
                f"Description: {comp.description}\n"
            )
            if comp.notes:
                content += "\nNotes:\n" + "\n".join(f"  - {n}" for n in comp.notes[-10:])

            atom_id = kb.ingest_training_result(
                category=module.category,
                title=f"Training: {comp.name}",
                content=content,
                training_module=module.name,
                score=comp.current_score,
                tags=[module.category, "training", comp.name.lower().replace(" ", "_")],
            )
            comp.knowledge_atom_id = atom_id
            log.info("📝 Ingested as atom: %s → %s", comp.name, atom_id)

        except ImportError:
            log.warning("mos_knowledge not available — skipping atom ingestion")
        except Exception as exc:
            log.warning("Atom ingestion failed for %s: %s", comp.name, exc)

    def _notify_completion(self, module: TrainingModule) -> None:
        """Notify Kevin that a training module completed."""
        try:
            from core.mos_notifications import get_notifications
            notifs = get_notifications()
            passed = sum(1 for c in module.components if c.status == ComponentStatus.PASSED)
            total = len(module.components)
            notifs.create(
                f"Training complete: {module.name} ({passed}/{total} components passed, "
                f"score: {module.overall_score:.1f}%)",
                notif_type="info", priority=4, source_organ="mos_training",
            )
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # QUERY
    # ══════════════════════════════════════════════════════════════════════════

    def get_module(self, module_id: str) -> TrainingModule | None:
        return self.modules.get(module_id)

    def active_modules(self) -> list[TrainingModule]:
        return [m for m in self.modules.values() if m.status == "active"]

    def completed_modules(self) -> list[TrainingModule]:
        return [m for m in self.modules.values() if m.status == "completed"]

    def module_summary(self, module_id: str) -> str:
        """Human-readable summary of a module's progress."""
        m = self.modules.get(module_id)
        if not m:
            return f"Module {module_id} not found"

        lines = [
            f"\n🎯 {m.name} ({m.status})",
            f"   Goal: {m.goal}",
            f"   Progress: {m.progress_pct:.1f}% | Score: {m.overall_score:.1f}",
            f"   Components:",
        ]
        for c in m.components:
            icon = {"passed": "✅", "failed": "❌", "training": "🔄",
                    "active": "▶️", "pending": "⬜", "skipped": "⏭️"}.get(c.status.value, "❓")
            lines.append(f"     {icon} {c.name}: {c.current_score:.0f}/{c.target_score:.0f} "
                         f"({c.iterations} iters)")
        return "\n".join(lines)

    # ══════════════════════════════════════════════════════════════════════════
    # STATE PERSISTENCE
    # ══════════════════════════════════════════════════════════════════════════

    def _save_state(self) -> None:
        try:
            state = {
                "modules": {mid: m.to_dict() for mid, m in self.modules.items()},
                "timestamp": time.time(),
            }
            spath = paths.training / "training_state.json"
            spath.parent.mkdir(parents=True, exist_ok=True)
            tmp = spath.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
            tmp.rename(spath)
        except Exception as exc:
            log.warning("Training state save failed: %s", exc)

    def _load_state(self) -> None:
        try:
            spath = paths.training / "training_state.json"
            if spath.exists():
                state = json.loads(spath.read_text(encoding="utf-8"))
                for mid, mdata in state.get("modules", {}).items():
                    self.modules[mid] = TrainingModule.from_dict(mdata)
                log.info("📦 Training state loaded: %d modules", len(self.modules))
        except Exception as exc:
            log.warning("Training state load failed: %s", exc)

    def _update_db(self, module: TrainingModule, comp: TrainingComponent) -> None:
        try:
            conn = get_db()
            if conn:
                conn.execute("""
                    INSERT INTO training_records
                        (module, component, progress_pct, score, iterations, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (module.name, comp.name, comp.progress_pct,
                      comp.current_score, comp.iterations, comp.status.value))
                conn.commit()
                conn.close()
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[TrainingEngine] = None

def get_training() -> TrainingEngine:
    """Get global TrainingEngine singleton."""
    global _instance
    if _instance is None:
        _instance = TrainingEngine()
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    trainer = get_training()

    if "--list" in sys.argv:
        active = trainer.active_modules()
        done = trainer.completed_modules()
        print(f"\n📋 Training Modules: {len(active)} active, {len(done)} completed")
        for m in active:
            print(trainer.module_summary(m.id))
        for m in done:
            print(trainer.module_summary(m.id))

    elif "--create" in sys.argv:
        # Demo module
        module = trainer.create_module(
            "Demo Training", "Test the training engine",
            category="general",
            components=["Component A", "Component B", "Component C"],
        )
        print(f"✅ Created: {module.id}")
        print(trainer.module_summary(module.id))

    elif "--demo" in sys.argv:
        # Full demo with auto-scoring
        module = trainer.create_module(
            "Demo Training", "Test the training engine",
            category="general",
            components=["Alpha", "Beta", "Gamma"],
            max_iterations_per=5,
        )
        import random
        trainer.run_module(module.id, lambda c: min(100, c.current_score + random.uniform(20, 40)))
        print(trainer.module_summary(module.id))

    else:
        print("mos_training.py — Aggressive Component Training Engine")
        print("  --list      Show all training modules")
        print("  --create    Create demo module")
        print("  --demo      Run full demo with auto-scoring")
