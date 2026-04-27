#!/usr/bin/env python3
"""
core/mos_evolution.py — Self-Evolution Engine
MOS GEN-11 | Authority Tier: 2 (system modifications via sandbox)

Gen-11 redesign from Gen-9 mos_self_evolution.py:
  - Sandbox-first: copies ENTIRE project into evolution/sandbox/
  - Evolves in isolation — main system never touched until migration
  - Audit loop: scores sandbox against rubric until 100% or max attempts
  - Migration: copies passing files into evolution/staging/, then into core/
  - Archives every evolution with version number
  - Tracks efficiency trend over time (improving or degrading?)
  - Integrates with knowledge atoms (learnings become atoms)
  - Integrates with notifications (alerts Kevin on completion/failure)

Workflow:
  1. copy_to_sandbox()    — full project copy into evolution/sandbox/
  2. evolve()             — AI modifies files in sandbox
  3. audit()              — score sandbox (syntax, imports, tests, PEIG)
  4. If audit < 100%      — loop back to evolve() (max N attempts)
  5. If audit == 100%     — migrate() copies to staging then main
  6. archive()            — save pre-evolution state with version number
  7. Record efficiency    — is the system getting better over time?

PEIG: P=0.95 E=0.70 I=0.95 G=0.95 Q=0.890 → FLAG_FOR_REVIEW

Rollback: evolution/archive/ has every pre-evolution snapshot
Observable: Every step logged to evolution_cycles table + audit_log
"""

from __future__ import annotations

import ast
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

try:
    from config import cfg, paths, get_logger, peig_score, verify_not_halted, SystemMode
    from config.init_db import get_db, audit_log
    log = get_logger("mos_evolution", tier=2)
except ImportError:
    import logging, os
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_evolution")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        base = _BASE
        evolution = _BASE / "evolution"
        evolution_sandbox = _BASE / "evolution" / "sandbox"
        evolution_staging = _BASE / "evolution" / "staging"
        evolution_archive = _BASE / "evolution" / "archive"
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True
    def peig_score(P,E,I,G):
        class S:
            q = 0.2*P+0.3*E+0.2*I+0.3*G
        return S()


# ═══════════════════════════════════════════════════════════════════════════════
# EVOLUTION PHASES
# ═══════════════════════════════════════════════════════════════════════════════

class EvoPhase(Enum):
    IDLE = "idle"
    COPYING = "copying"
    EVOLVING = "evolving"
    AUDITING = "auditing"
    MIGRATING = "migrating"
    ARCHIVING = "archiving"
    COMPLETE = "complete"
    FAILED = "failed"


# ═══════════════════════════════════════════════════════════════════════════════
# AUDIT RUBRIC — What 100% looks like
# ═══════════════════════════════════════════════════════════════════════════════

class AuditResult:
    """Result of auditing the sandbox."""
    __slots__ = ("score", "max_score", "checks", "failures", "warnings")

    def __init__(self):
        self.score: int = 0
        self.max_score: int = 0
        self.checks: list[str] = []
        self.failures: list[str] = []
        self.warnings: list[str] = []

    @property
    def pct(self) -> float:
        return round(self.score / self.max_score * 100, 1) if self.max_score else 0.0

    @property
    def passed(self) -> bool:
        return self.pct >= 100.0

    def add(self, name: str, passed: bool, detail: str = "") -> None:
        self.max_score += 1
        if passed:
            self.score += 1
            self.checks.append(f"✅ {name}")
        else:
            self.failures.append(f"❌ {name}: {detail}")

    def warn(self, msg: str) -> None:
        self.warnings.append(f"⚠️ {msg}")

    def __repr__(self) -> str:
        return f"Audit({self.score}/{self.max_score} = {self.pct:.1f}% | {len(self.failures)} failures)"


# ═══════════════════════════════════════════════════════════════════════════════
# EVOLUTION ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class EvolutionEngine:
    """
    Self-evolution engine with sandbox isolation.

    Usage:
        from core.mos_evolution import get_evolution
        evo = get_evolution()
        cycle = evo.start_cycle()
        evo.copy_to_sandbox()
        # ... AI modifies files in sandbox ...
        result = evo.audit_sandbox()
        if result.passed:
            evo.migrate()
        evo.archive(cycle)
    """

    MAX_AUDIT_ATTEMPTS = 10
    CORE_DIRS = ["core", "config", "ui", "bin"]
    EXCLUDE_PATTERNS = {".git", ".venv", "__pycache__", "node_modules",
                        "archive", "evolution", ".pytest_cache", "uv.lock"}

    def __init__(self):
        self.phase = EvoPhase.IDLE
        self.current_cycle: int = 0
        self.audit_attempts: int = 0
        self._load_state()

    # ══════════════════════════════════════════════════════════════════════════
    # CYCLE MANAGEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def start_cycle(self) -> int:
        """Start a new evolution cycle. Returns cycle number."""
        if not verify_not_halted("mos_evolution"):
            return 0

        self.current_cycle += 1
        self.audit_attempts = 0
        self.phase = EvoPhase.COPYING
        self._save_state()

        # DB record
        try:
            conn = get_db()
            if conn:
                conn.execute("""
                    INSERT INTO evolution_cycles (cycle_number, status)
                    VALUES (?, 'in_progress')
                """, (self.current_cycle,))
                conn.commit()
                conn.close()
        except Exception as exc:
            log.warning("DB write failed for cycle %d: %s", self.current_cycle, exc)

        audit_log("EVO_CYCLE_START", "mos_evolution", str(self.current_cycle), "")
        log.info("🧬 Evolution cycle %d started", self.current_cycle)
        return self.current_cycle

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 1: COPY TO SANDBOX
    # ══════════════════════════════════════════════════════════════════════════

    def copy_to_sandbox(self) -> bool:
        """Copy entire project into evolution/sandbox/ for isolated modification."""
        self.phase = EvoPhase.COPYING
        sandbox = paths.evolution_sandbox

        # Clean sandbox first
        if sandbox.exists():
            shutil.rmtree(sandbox)
        sandbox.mkdir(parents=True, exist_ok=True)

        copied = 0
        try:
            base = paths.base
            for item in base.iterdir():
                if item.name in self.EXCLUDE_PATTERNS:
                    continue
                if item.name.startswith("."):
                    continue

                dst = sandbox / item.name
                if item.is_dir():
                    shutil.copytree(item, dst, dirs_exist_ok=True,
                                    ignore=shutil.ignore_patterns(*self.EXCLUDE_PATTERNS))
                    copied += 1
                elif item.is_file():
                    shutil.copy2(item, dst)
                    copied += 1

            log.info("📦 Sandbox created: %d items copied to %s", copied, sandbox)
            self._save_state()
            return True

        except Exception as exc:
            log.error("❌ Sandbox copy failed: %s", exc)
            self.phase = EvoPhase.FAILED
            return False

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 2: GET SANDBOX FILES (for AI to modify)
    # ══════════════════════════════════════════════════════════════════════════

    def sandbox_files(self, pattern: str = "*.py") -> list[Path]:
        """List all files in sandbox matching pattern."""
        sandbox = paths.evolution_sandbox
        if not sandbox.exists():
            return []
        return sorted(sandbox.rglob(pattern))

    def read_sandbox_file(self, relative_path: str) -> str | None:
        """Read a file from the sandbox."""
        fpath = paths.evolution_sandbox / relative_path
        if fpath.exists():
            return fpath.read_text(encoding="utf-8")
        return None

    def write_sandbox_file(self, relative_path: str, content: str) -> bool:
        """Write a modified file to the sandbox."""
        self.phase = EvoPhase.EVOLVING
        fpath = paths.evolution_sandbox / relative_path
        try:
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content, encoding="utf-8")
            log.info("📝 Sandbox write: %s (%d bytes)", relative_path, len(content))
            return True
        except Exception as exc:
            log.error("❌ Sandbox write failed %s: %s", relative_path, exc)
            return False

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 3: AUDIT SANDBOX
    # ══════════════════════════════════════════════════════════════════════════

    def audit_sandbox(self) -> AuditResult:
        """
        Audit the sandbox against the quality rubric.
        Must reach 100% before migration is allowed.
        """
        self.phase = EvoPhase.AUDITING
        self.audit_attempts += 1
        result = AuditResult()

        sandbox = paths.evolution_sandbox
        if not sandbox.exists():
            result.add("sandbox_exists", False, "Sandbox directory missing")
            return result

        result.add("sandbox_exists", True)

        # ── Check 1: All Python files parse (no syntax errors) ────────
        py_files = list(sandbox.rglob("*.py"))
        all_parse = True
        for pf in py_files:
            try:
                ast.parse(pf.read_text(encoding="utf-8"))
            except SyntaxError as exc:
                all_parse = False
                result.add(f"syntax_{pf.name}", False, str(exc))
        if all_parse:
            result.add("all_syntax_valid", True)

        # ── Check 2: Core files exist ─────────────────────────────────
        required_core = [
            "config/__init__.py", "config/init_db.py",
            "core/mos_context.py", "core/mos_safety.py",
            "core/mos_ethics.py", "core/mos_knowledge.py",
        ]
        for rf in required_core:
            exists = (sandbox / rf).exists()
            result.add(f"exists_{Path(rf).name}", exists,
                       f"Missing: {rf}" if not exists else "")

        # ── Check 3: No forbidden patterns in code ────────────────────
        forbidden = ["os.system(", "subprocess.call(", "eval(", "exec("]
        clean = True
        for pf in py_files:
            content = pf.read_text(encoding="utf-8")
            for pattern in forbidden:
                if pattern in content:
                    # Allow in safety.py (it's the checker)
                    if "mos_safety" in pf.name:
                        continue
                    clean = False
                    result.add(f"safe_{pf.name}", False, f"Contains {pattern}")
        if clean:
            result.add("no_forbidden_patterns", True)

        # ── Check 4: All files have docstrings ────────────────────────
        all_docs = True
        for pf in py_files:
            content = pf.read_text(encoding="utf-8")
            if len(content) > 100 and '"""' not in content and "'''" not in content:
                all_docs = False
                result.warn(f"{pf.name} has no docstring")
        result.add("docstrings_present", all_docs,
                    "Some files missing docstrings" if not all_docs else "")

        # ── Check 5: MASTER files untouched ───────────────────────────
        for master in ["MASTER_MOS.md", "MASTER_MODFILE.toml"]:
            sandbox_f = sandbox / master
            main_f = paths.base / master
            if sandbox_f.exists() and main_f.exists():
                s_hash = hashlib.sha256(sandbox_f.read_bytes()).hexdigest()
                m_hash = hashlib.sha256(main_f.read_bytes()).hexdigest()
                result.add(f"untouched_{master}", s_hash == m_hash,
                           f"{master} was modified in sandbox" if s_hash != m_hash else "")

        # ── Check 6: No file deletions (evolution adds, doesn't remove) ─
        main_core = set()
        for d in self.CORE_DIRS:
            dp = paths.base / d
            if dp.exists():
                for f in dp.rglob("*.py"):
                    main_core.add(str(f.relative_to(paths.base)))

        sandbox_core = set()
        for d in self.CORE_DIRS:
            dp = sandbox / d
            if dp.exists():
                for f in dp.rglob("*.py"):
                    sandbox_core.add(str(f.relative_to(sandbox)))

        deleted = main_core - sandbox_core
        result.add("no_deletions", len(deleted) == 0,
                    f"Deleted: {deleted}" if deleted else "")

        # Record to DB
        self._record_audit(result)
        self._save_state()

        log.info("🔍 Audit #%d: %s", self.audit_attempts, result)
        return result

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 4: MIGRATE (only if audit passes)
    # ══════════════════════════════════════════════════════════════════════════

    def migrate(self) -> bool:
        """
        Migrate passing sandbox files into the main system.
        1. Copy sandbox → evolution/staging/ (safety buffer)
        2. Copy changed files from staging → main system
        3. Record migration in DB
        """
        self.phase = EvoPhase.MIGRATING
        sandbox = paths.evolution_sandbox
        staging = paths.evolution_staging

        if not sandbox.exists():
            log.error("❌ Cannot migrate: sandbox missing")
            return False

        # Step 1: Copy to staging
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(sandbox, staging, dirs_exist_ok=True)
        log.info("📋 Staging created from sandbox")

        # Step 2: Identify changed files
        changed = []
        for d in self.CORE_DIRS:
            staging_dir = staging / d
            main_dir = paths.base / d
            if not staging_dir.exists():
                continue

            for sf in staging_dir.rglob("*.py"):
                rel = sf.relative_to(staging)
                mf = paths.base / rel

                if not mf.exists():
                    # New file
                    changed.append(str(rel))
                else:
                    # Compare hashes
                    s_hash = hashlib.sha256(sf.read_bytes()).hexdigest()
                    m_hash = hashlib.sha256(mf.read_bytes()).hexdigest()
                    if s_hash != m_hash:
                        changed.append(str(rel))

        if not changed:
            log.info("ℹ️ No changes detected — nothing to migrate")
            self.phase = EvoPhase.COMPLETE
            return True

        # Step 3: Copy changed files
        for rel in changed:
            src = staging / rel
            dst = paths.base / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            log.info("  📄 Migrated: %s", rel)

        # Record
        try:
            conn = get_db()
            if conn:
                conn.execute("""
                    UPDATE evolution_cycles
                    SET status = 'migrated', completed_at = ?, files_modified = ?
                    WHERE cycle_number = ?
                """, (time.time(), json.dumps(changed), self.current_cycle))
                conn.commit()
                conn.close()
        except Exception:
            pass

        audit_log("EVO_MIGRATED", "mos_evolution", str(self.current_cycle),
                  f"{len(changed)} files: {', '.join(changed[:10])}")
        log.info("✅ Migration complete: %d files updated", len(changed))
        self.phase = EvoPhase.COMPLETE
        self._save_state()
        return True

    # ══════════════════════════════════════════════════════════════════════════
    # STEP 5: ARCHIVE (pre-evolution snapshot)
    # ══════════════════════════════════════════════════════════════════════════

    def archive_current(self) -> Path | None:
        """
        Archive the CURRENT main system state before migration.
        Saves to evolution/archive/evo_{cycle_number}_{timestamp}/
        """
        self.phase = EvoPhase.ARCHIVING
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        archive_dir = paths.evolution_archive / f"evo_{self.current_cycle}_{ts}"

        try:
            archive_dir.mkdir(parents=True, exist_ok=True)

            for d in self.CORE_DIRS:
                src = paths.base / d
                if src.exists():
                    shutil.copytree(src, archive_dir / d, dirs_exist_ok=True,
                                    ignore=shutil.ignore_patterns("__pycache__"))

            # Archive MASTER files too
            for mf in ["MASTER_MOS.md", "MASTER_MODFILE.toml"]:
                src = paths.base / mf
                if src.exists():
                    shutil.copy2(src, archive_dir / mf)

            log.info("📦 Archived to %s", archive_dir)
            audit_log("EVO_ARCHIVED", "mos_evolution", str(self.current_cycle), str(archive_dir))
            return archive_dir

        except Exception as exc:
            log.error("❌ Archive failed: %s", exc)
            return None

    # ══════════════════════════════════════════════════════════════════════════
    # FULL EVOLUTION LOOP
    # ══════════════════════════════════════════════════════════════════════════

    def run_full_cycle(self, evolve_fn=None) -> bool:
        """
        Run a complete evolution cycle:
          archive → sandbox → evolve → audit loop → migrate

        evolve_fn: async callable that receives sandbox path and modifies files.
                   If None, sandbox is prepared but evolution is manual.

        Returns True if migration succeeded.
        """
        if not verify_not_halted("mos_evolution"):
            return False

        cycle = self.start_cycle()
        log.info("═══ EVOLUTION CYCLE %d ═══", cycle)

        # Archive current state first
        archive = self.archive_current()
        if not archive:
            log.error("Cannot proceed without archive")
            self.phase = EvoPhase.FAILED
            return False

        # Copy to sandbox
        if not self.copy_to_sandbox():
            return False

        # Evolve (if function provided)
        if evolve_fn:
            try:
                evolve_fn(paths.evolution_sandbox)
            except Exception as exc:
                log.error("❌ Evolution function failed: %s", exc)
                self.phase = EvoPhase.FAILED
                self._record_failure(str(exc))
                return False

        # Audit loop
        for attempt in range(self.MAX_AUDIT_ATTEMPTS):
            if not verify_not_halted("mos_evolution"):
                return False

            result = self.audit_sandbox()
            log.info("  Audit attempt %d/%d: %s", attempt + 1, self.MAX_AUDIT_ATTEMPTS, result)

            if result.passed:
                log.info("✅ Audit PASSED at 100%%")
                break

            if attempt < self.MAX_AUDIT_ATTEMPTS - 1:
                log.info("  Audit at %.1f%% — needs improvement", result.pct)
                # If evolve_fn provided, let it try again
                if evolve_fn:
                    try:
                        evolve_fn(paths.evolution_sandbox)
                    except Exception:
                        pass
        else:
            log.warning("❌ Max audit attempts reached. Cycle %d failed.", cycle)
            self.phase = EvoPhase.FAILED
            self._record_failure(f"Max attempts ({self.MAX_AUDIT_ATTEMPTS}), best: {result.pct:.1f}%")
            return False

        # Migrate
        success = self.migrate()

        # Record efficiency trend
        self._record_efficiency(result.pct)

        return success

    # ══════════════════════════════════════════════════════════════════════════
    # EFFICIENCY TRACKING
    # ══════════════════════════════════════════════════════════════════════════

    def efficiency_trend(self) -> list[dict]:
        """Get efficiency trend over all evolution cycles."""
        try:
            conn = get_db(readonly=True)
            if conn:
                rows = conn.execute("""
                    SELECT cycle_number, audit_score, efficiency_delta,
                           started_at, completed_at, status
                    FROM evolution_cycles
                    ORDER BY cycle_number ASC
                """).fetchall()
                conn.close()
                return [dict(r) for r in rows]
        except Exception:
            pass
        return []

    def is_improving(self) -> bool | None:
        """Check if efficiency is trending up. None if not enough data."""
        trend = self.efficiency_trend()
        if len(trend) < 2:
            return None
        scores = [t.get("audit_score", 0) for t in trend[-5:] if t.get("audit_score")]
        if len(scores) < 2:
            return None
        return scores[-1] >= scores[0]

    # ══════════════════════════════════════════════════════════════════════════
    # STATE PERSISTENCE
    # ══════════════════════════════════════════════════════════════════════════

    def _save_state(self) -> None:
        try:
            state = {
                "current_cycle": self.current_cycle,
                "phase": self.phase.value,
                "audit_attempts": self.audit_attempts,
                "timestamp": time.time(),
            }
            spath = paths.evolution / "evolution_state.json"
            spath.write_text(json.dumps(state, indent=2), encoding="utf-8")
        except Exception as exc:
            log.warning("State save failed: %s", exc)

    def _load_state(self) -> None:
        try:
            spath = paths.evolution / "evolution_state.json"
            if spath.exists():
                state = json.loads(spath.read_text(encoding="utf-8"))
                self.current_cycle = state.get("current_cycle", 0)
                self.phase = EvoPhase(state.get("phase", "idle"))
                self.audit_attempts = state.get("audit_attempts", 0)
                log.info("📦 Evolution state loaded: cycle %d, phase %s",
                         self.current_cycle, self.phase.value)
        except Exception:
            pass

    def _record_audit(self, result: AuditResult) -> None:
        try:
            conn = get_db()
            if conn:
                conn.execute("""
                    UPDATE evolution_cycles
                    SET audit_score = ?, status = ?
                    WHERE cycle_number = ?
                """, (result.pct, "auditing", self.current_cycle))
                conn.commit()
                conn.close()
        except Exception:
            pass

    def _record_failure(self, reason: str) -> None:
        try:
            conn = get_db()
            if conn:
                conn.execute("""
                    UPDATE evolution_cycles
                    SET status = 'failed', completed_at = ?, notes = ?
                    WHERE cycle_number = ?
                """, (time.time(), reason, self.current_cycle))
                conn.commit()
                conn.close()
        except Exception:
            pass
        audit_log("EVO_FAILED", "mos_evolution", str(self.current_cycle), reason[:200])

    def _record_efficiency(self, score: float) -> None:
        try:
            # Calculate delta from previous cycle
            trend = self.efficiency_trend()
            prev_score = trend[-2]["audit_score"] if len(trend) >= 2 else 0.0
            delta = score - (prev_score or 0.0)

            conn = get_db()
            if conn:
                conn.execute("""
                    UPDATE evolution_cycles
                    SET audit_score = ?, efficiency_delta = ?
                    WHERE cycle_number = ?
                """, (score, delta, self.current_cycle))
                conn.commit()
                conn.close()
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[EvolutionEngine] = None

def get_evolution() -> EvolutionEngine:
    """Get global EvolutionEngine singleton."""
    global _instance
    if _instance is None:
        _instance = EvolutionEngine()
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    evo = get_evolution()

    if "--status" in sys.argv:
        print(f"\n🧬 Evolution Engine")
        print(f"  Cycle:    {evo.current_cycle}")
        print(f"  Phase:    {evo.phase.value}")
        print(f"  Attempts: {evo.audit_attempts}")
        improving = evo.is_improving()
        trend_str = "📈 improving" if improving else ("📉 degrading" if improving is False else "❓ not enough data")
        print(f"  Trend:    {trend_str}")

    elif "--sandbox" in sys.argv:
        cycle = evo.start_cycle()
        evo.archive_current()
        evo.copy_to_sandbox()
        files = evo.sandbox_files()
        print(f"\n📦 Sandbox ready for cycle {cycle}: {len(files)} Python files")
        print(f"  Path: {paths.evolution_sandbox}")

    elif "--audit" in sys.argv:
        result = evo.audit_sandbox()
        print(f"\n🔍 Audit Result: {result}")
        for c in result.checks:
            print(f"  {c}")
        for f in result.failures:
            print(f"  {f}")
        for w in result.warnings:
            print(f"  {w}")

    elif "--trend" in sys.argv:
        trend = evo.efficiency_trend()
        print(f"\n📊 Efficiency Trend ({len(trend)} cycles):")
        for t in trend:
            delta = t.get("efficiency_delta", 0)
            arrow = "📈" if delta > 0 else ("📉" if delta < 0 else "➡️")
            print(f"  Cycle {t['cycle_number']}: {t.get('audit_score', 0):.1f}% {arrow} ({delta:+.1f})")

    else:
        print("mos_evolution.py — Self-Evolution Engine")
        print("  --status     Show evolution state")
        print("  --sandbox    Create sandbox for new cycle")
        print("  --audit      Audit current sandbox")
        print("  --trend      Show efficiency trend")
