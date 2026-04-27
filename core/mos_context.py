#!/usr/bin/env python3
"""
core/mos_context.py — Anti-Confusion Context Persistence Organ
MOS GEN-11 | Authority Tier: 1 (reversible writes to config/)

THE ONE RULE: This system must never come online confused.

Gen-11 Evolution from Gen-9:
  + Full SystemMode state machine (12 modes, validated transitions)
  + Notification queue (pending inquiries for Kevin — no noise)
  + Knowledge atom reference tracking (what atoms are loaded/needed)
  + Training state persistence (current module, progress, scores)
  + Evolution cycle tracking (sandbox state, audit score, migration log)
  + Work priority queue (AI always has something to do)
  + Conversation mode state (pause everything, resume cleanly)
  + Sleep/Dream state (frozen, instant resume, dream log)
  + "Never stop working" fallback task selection

PEIG:
  P=0.95  E=0.98  I=1.00  G=0.95  Q=0.966 → AUTO-EXECUTE

Rollback: Delete context_atom.json → system starts fresh (safe)
Observable: Every mode change, notification, and save is logged
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# ── Config import ─────────────────────────────────────────────────────────────
try:
    from config import (
        cfg, paths, get_logger, peig_score,
        is_protocol_zero, activate_protocol_zero, verify_not_halted,
        SystemMode, can_transition, MODE_MAX_DURATION, NON_WORK_MODES,
    )
    log = get_logger("mos_context", tier=1)
except ImportError:
    # Standalone fallback for testing
    import sys
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [mos_context] %(levelname)s %(message)s")
    log = logging.getLogger("mos_context")

    class _FakePaths:
        config = _BASE / "config"
        logs = _BASE / "logs"
        context_atom = _BASE / "config" / "context_atom.json"
        notifications_pending = _BASE / "notifications" / "pending"
    paths = _FakePaths()

    class SystemMode:
        IDLE = "IDLE"; WORK = "WORK"; CONVERSATION = "CONVERSATION"
        SLEEP = "SLEEP"; PROTOCOL_ZERO = "PROTOCOL_ZERO"

    def is_protocol_zero():
        return os.environ.get("MOS_KILL_CODE", "") == "SOVEREIGN_HALT_7X9K2"
    def can_transition(a, b): return True
    NON_WORK_MODES = set()
    MODE_MAX_DURATION = {}
    cfg = None


# ═══════════════════════════════════════════════════════════════════════════════
# HUNT PHASE STATE MACHINE (within WORK mode)
# ═══════════════════════════════════════════════════════════════════════════════

HUNT_PHASES = {
    "IDLE", "PASSIVE_RECON", "AWAITING_KEVIN_ACTIVE_APPROVAL",
    "ACTIVE_SCAN", "TRIAGE", "REPORT_DRAFTING",
    "AWAITING_KEVIN_REVIEW", "REPORT_SUBMITTED", "PROTOCOL_ZERO",
}

HUNT_TRANSITIONS: dict[str, set[str]] = {
    "IDLE":                           {"PASSIVE_RECON", "PROTOCOL_ZERO"},
    "PASSIVE_RECON":                  {"AWAITING_KEVIN_ACTIVE_APPROVAL", "TRIAGE", "IDLE", "PROTOCOL_ZERO"},
    "AWAITING_KEVIN_ACTIVE_APPROVAL": {"ACTIVE_SCAN", "IDLE", "PROTOCOL_ZERO"},
    "ACTIVE_SCAN":                    {"TRIAGE", "IDLE", "PROTOCOL_ZERO"},
    "TRIAGE":                         {"REPORT_DRAFTING", "ACTIVE_SCAN", "IDLE", "PROTOCOL_ZERO"},
    "REPORT_DRAFTING":                {"AWAITING_KEVIN_REVIEW", "TRIAGE", "PROTOCOL_ZERO"},
    "AWAITING_KEVIN_REVIEW":          {"REPORT_SUBMITTED", "REPORT_DRAFTING", "PROTOCOL_ZERO"},
    "REPORT_SUBMITTED":               {"IDLE", "PASSIVE_RECON", "PROTOCOL_ZERO"},
    "PROTOCOL_ZERO":                  set(),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ═══════════════════════════════════════════════════════════════════════════════
# BLANK CONTEXT ATOM — Default state for new sessions
# ═══════════════════════════════════════════════════════════════════════════════

def _blank_atom() -> dict:
    """Fresh, valid context atom for a new session."""
    return {
        "schema_version":       "11.1",
        "session_id":           str(uuid.uuid4()),
        "timestamp":            _now(),
        "operator":             "Kevin Monette",
        "ai_entity":            "COSMIC-GEMMA",
        "mos_version":          "11.0.0",

        # ── System Mode ───────────────────────────────────────────────
        "system_mode":          "IDLE",
        "previous_mode":        None,
        "mode_entered_at":      _now(),
        "mode_history":         [],          # [{from, to, at, reason}]

        # ── Hunt Phase (active within WORK mode) ──────────────────────
        "hunt_phase":           "IDLE",
        "last_completed_step":  "System initialized — no prior session",
        "next_step":            "Kevin chooses a mode or defines a program",
        "phase_history":        [],

        # ── Active Program (bug bounty) ───────────────────────────────
        "active_program":       None,

        # ── Counters ──────────────────────────────────────────────────
        "pending_findings":         0,
        "confirmed_findings":       0,
        "reports_awaiting_review":  0,
        "reports_submitted":        0,
        "total_bounty_earned":      0.0,

        # ── Notification Queue (inquiries for Kevin) ──────────────────
        "notifications": [],
        # Shape: [{id, type, message, priority, created_at, resolved}]

        # ── Knowledge Atom References ─────────────────────────────────
        "active_knowledge_refs": [],    # Atom IDs currently loaded
        "knowledge_categories_loaded": [],  # Categories pulled this session

        # ── Training State ────────────────────────────────────────────
        "training": {
            "active_module":    None,
            "progress_pct":     0.0,
            "current_score":    0.0,
            "target_score":     100.0,
            "components":       [],       # Broken-down sub-goals
            "history":          [],       # [{module, score, completed_at}]
        },

        # ── Evolution State ───────────────────────────────────────────
        "evolution": {
            "cycle_number":     0,
            "in_progress":      False,
            "sandbox_ready":    False,
            "audit_score":      0.0,
            "target_score":     100.0,
            "files_modified":   [],
            "last_migration":   None,     # ISO timestamp
            "efficiency_trend": [],       # [{cycle, score, timestamp}]
        },

        # ── Work Priority Queue ───────────────────────────────────────
        "work_queue": [],
        # Shape: [{id, task, priority, mode, created_at, status}]

        # ── Conversation State ────────────────────────────────────────
        "conversation": {
            "active":           False,
            "paused_mode":      None,     # Mode to resume after conversation
            "paused_step":      None,
            "last_kevin_msg_at": None,
            "idle_timeout_sec": 300,      # 5 min idle → exit conversation
        },

        # ── Dream Log ─────────────────────────────────────────────────
        "dream_log": [],
        # Shape: [{dream_id, scenario, insights, timestamp}]

        # ── Scoring ───────────────────────────────────────────────────
        "peig_scores":          {},
        "session_peig_avg":     0.0,

        # ── Hardware ──────────────────────────────────────────────────
        "vram_status":          "available",
        "active_scans":         [],

        # ── Flags ─────────────────────────────────────────────────────
        "protocol_zero_active": False,
        "kevin_approval_pending": False,
        "approval_request":     None,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# CONTEXT MANAGER
# ═══════════════════════════════════════════════════════════════════════════════

class ContextManager:
    """
    Sovereign context persistence organ.
    Manages the context_atom.json — system's working memory across
    restarts, crashes, sleep cycles, and mode transitions.

    Usage:
        ctx = get_context()
        await ctx.load()
        await ctx.startup_announce()
        ctx.set_mode(SystemMode.WORK, reason="Starting bug hunt")
        ctx.set_hunt_phase("PASSIVE_RECON", "Running subfinder on target.com")
        ctx.notify_kevin("Need approval for active scan on target.com", priority=2)
    """

    AUTOSAVE_INTERVAL = 300

    def __init__(self, atom_path: Optional[Path] = None):
        self._path = atom_path or (paths.context_atom if paths else Path.home() / "MOS_COSMIC" / "config" / "context_atom.json")
        self._atom: dict = {}
        self._dirty = False
        self._lock = asyncio.Lock()
        self._loaded = False

    # ══════════════════════════════════════════════════════════════════════════
    # LOAD / SAVE
    # ══════════════════════════════════════════════════════════════════════════

    async def load(self) -> dict:
        """Load context atom from disk. Corrupt/missing → fresh start."""
        async with self._lock:
            if self._path.exists():
                try:
                    raw = self._path.read_text(encoding="utf-8")
                    loaded = json.loads(raw)
                    self._atom = self._merge_with_defaults(loaded)
                    self._loaded = True
                    log.info("✅ Context loaded | mode=%s | hunt=%s | session=%s",
                             self._atom["system_mode"],
                             self._atom["hunt_phase"],
                             self._atom["session_id"][:8])
                    return self._atom
                except (json.JSONDecodeError, KeyError, TypeError) as exc:
                    log.warning("⚠️ Context corrupt (%s) — starting fresh", exc)

            self._atom = _blank_atom()
            self._loaded = True
            self._dirty = True
            log.info("📋 New session | id=%s", self._atom["session_id"][:8])
            await self._write()
            return self._atom

    def _merge_with_defaults(self, loaded: dict) -> dict:
        """Ensure all keys exist (handles schema upgrades gracefully)."""
        defaults = _blank_atom()
        merged = {**defaults, **loaded}
        # Deep-merge nested dicts
        for key in ("training", "evolution", "conversation"):
            if key in defaults and isinstance(defaults[key], dict):
                merged[key] = {**defaults[key], **loaded.get(key, {})}
        return merged

    async def save(self) -> None:
        """Save if dirty. Atomic write."""
        async with self._lock:
            if not self._dirty:
                return
            await self._write()
            self._dirty = False

    async def _write(self) -> None:
        """Atomic write: tmp → rename."""
        self._atom["timestamp"] = _now()
        tmp = self._path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self._atom, indent=2), encoding="utf-8")
            tmp.rename(self._path)
        except Exception as exc:
            log.error("❌ Save failed: %s", exc)
            tmp.unlink(missing_ok=True)

    async def force_save(self) -> None:
        """Save regardless of dirty flag."""
        async with self._lock:
            self._dirty = True
            await self._write()
            self._dirty = False

    # ══════════════════════════════════════════════════════════════════════════
    # STARTUP ANNOUNCEMENT
    # ══════════════════════════════════════════════════════════════════════════

    async def startup_announce(self) -> str:
        """Anti-confusion startup. Always call first on every boot."""
        if not self._loaded:
            await self.load()

        a = self._atom
        program = a.get("active_program")
        prog_name = program["name"] if program else "None"
        platform = program["platform"] if program else "—"
        mode = a["system_mode"]
        hunt = a["hunt_phase"]
        notifs = len([n for n in a.get("notifications", []) if not n.get("resolved")])
        evo = a.get("evolution", {})
        trn = a.get("training", {})

        lines = [
            "",
            "╔══════════════════════════════════════════════════════════════╗",
            "║  COSMIC-GEMMA — CONTEXT RESTORATION                          ║",
            f"║  {_now()[:19].replace('T',' ')}                                  ║",
            "╠══════════════════════════════════════════════════════════════╣",
            f"║  Session:     {a['session_id'][:16]:<46}║",
            f"║  System Mode: {mode:<46}║",
            f"║  Hunt Phase:  {hunt:<46}║",
            f"║  Target:      {prog_name:<46}║",
            f"║  Platform:    {platform:<46}║",
            "╠══════════════════════════════════════════════════════════════╣",
            f"║  Last step:   {str(a['last_completed_step'])[:46]:<46}║",
            f"║  Next step:   {str(a['next_step'])[:46]:<46}║",
            "╠══════════════════════════════════════════════════════════════╣",
            f"║  Pending findings:    {a['pending_findings']:<38}║",
            f"║  Reports for review:  {a['reports_awaiting_review']:<38}║",
            f"║  Total bounty:        ${a['total_bounty_earned']:<37.2f}║",
            f"║  Notifications:       {notifs:<38}║",
            "╠══════════════════════════════════════════════════════════════╣",
            f"║  Evolution cycle:     {evo.get('cycle_number', 0):<38}║",
            f"║  Evolution score:     {evo.get('audit_score', 0.0):<38.1f}║",
            f"║  Training module:     {str(trn.get('active_module') or 'None')[:38]:<38}║",
            f"║  Training progress:   {trn.get('progress_pct', 0.0):<38.1f}║",
            "╠══════════════════════════════════════════════════════════════╣",
        ]

        if is_protocol_zero():
            lines.append("║  🚨 PROTOCOL-ZERO ACTIVE — awaiting Kevin restart          ║")
        elif a.get("kevin_approval_pending"):
            req = str(a.get("approval_request", "unknown"))[:38]
            lines.append(f"║  ⏸️  AWAITING KEVIN: {req:<40}║")
        elif notifs > 0:
            lines.append(f"║  📬 {notifs} notification(s) pending Kevin's response         ║")
        elif mode == "IDLE" and not program:
            lines.append("║  👉 Kevin: choose a mode or define a program                ║")
        else:
            lines.append("║  ✅ System clear — ready to continue                        ║")

        lines.append("╚══════════════════════════════════════════════════════════════╝")
        lines.append("")

        output = "\n".join(lines)
        print(output)
        log.info("Startup | mode=%s hunt=%s program=%s notifs=%d", mode, hunt, prog_name, notifs)
        return output

    # ══════════════════════════════════════════════════════════════════════════
    # SYSTEM MODE MANAGEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def set_mode(self, new_mode: SystemMode | str, reason: str = "") -> bool:
        """
        Transition to a new system mode.
        Validates transition, logs history, handles conversation pause/resume.
        """
        if isinstance(new_mode, str):
            try:
                new_mode = SystemMode[new_mode.upper()]
            except KeyError:
                log.error("❌ Unknown mode: %s", new_mode)
                return False

        current_str = self._atom.get("system_mode", "IDLE")
        try:
            current = SystemMode[current_str]
        except KeyError:
            current = SystemMode.IDLE

        if not can_transition(current, new_mode):
            log.error("❌ Illegal mode transition: %s → %s", current.name, new_mode.name)
            return False

        # Enforce non-work-mode rule
        if new_mode in NON_WORK_MODES and current == SystemMode.WORK:
            log.error("❌ Cannot enter %s directly from WORK. Go to IDLE first.", new_mode.name)
            return False

        # If entering CONVERSATION, save what we were doing
        if new_mode == SystemMode.CONVERSATION:
            self._atom["conversation"]["active"] = True
            self._atom["conversation"]["paused_mode"] = current.name
            self._atom["conversation"]["paused_step"] = self._atom.get("next_step", "")
            self._atom["conversation"]["last_kevin_msg_at"] = _now()

        # If leaving CONVERSATION, restore paused state info
        if current == SystemMode.CONVERSATION:
            self._atom["conversation"]["active"] = False

        # Record history
        entry = {"from": current.name, "to": new_mode.name, "at": _now(), "reason": reason}
        self._atom.setdefault("mode_history", []).append(entry)
        self._atom["mode_history"] = self._atom["mode_history"][-100:]

        self._atom["previous_mode"] = current.name
        self._atom["system_mode"] = new_mode.name
        self._atom["mode_entered_at"] = _now()
        self._dirty = True

        log.info("🔄 Mode: %s → %s | %s", current.name, new_mode.name, reason[:80] if reason else "")
        return True

    @property
    def mode(self) -> str:
        return self._atom.get("system_mode", "IDLE")

    @property
    def mode_enum(self) -> SystemMode:
        try:
            return SystemMode[self._atom.get("system_mode", "IDLE")]
        except KeyError:
            return SystemMode.IDLE

    def mode_elapsed_seconds(self) -> float:
        """How long we've been in the current mode."""
        entered = self._atom.get("mode_entered_at")
        if not entered:
            return 0.0
        try:
            entered_dt = datetime.fromisoformat(entered)
            return (datetime.now(timezone.utc) - entered_dt).total_seconds()
        except Exception:
            return 0.0

    def mode_expired(self) -> bool:
        """Check if current mode has exceeded its max duration."""
        max_dur = MODE_MAX_DURATION.get(self.mode_enum, 0)
        if max_dur == 0:
            return False
        return self.mode_elapsed_seconds() > max_dur

    # ══════════════════════════════════════════════════════════════════════════
    # HUNT PHASE MANAGEMENT (within WORK mode)
    # ══════════════════════════════════════════════════════════════════════════

    def set_hunt_phase(self, new_phase: str, last_step: str = "", next_step: str = "") -> bool:
        """Transition hunt phase. Validates state machine."""
        if new_phase not in HUNT_PHASES:
            log.error("❌ Unknown hunt phase: %s", new_phase)
            return False

        current = self._atom.get("hunt_phase", "IDLE")
        allowed = HUNT_TRANSITIONS.get(current, set())

        if new_phase not in allowed:
            log.error("❌ Illegal hunt transition: %s → %s (allowed: %s)",
                      current, new_phase, sorted(allowed))
            return False

        entry = {"from": current, "to": new_phase, "at": _now(), "last_step": last_step}
        self._atom.setdefault("phase_history", []).append(entry)
        self._atom["phase_history"] = self._atom["phase_history"][-50:]

        self._atom["hunt_phase"] = new_phase
        self._atom["last_completed_step"] = last_step or self._atom.get("last_completed_step", "")
        self._atom["next_step"] = next_step
        self._dirty = True

        log.info("🔄 Hunt: %s → %s | %s", current, new_phase, last_step[:60] if last_step else "")
        return True

    @property
    def hunt_phase(self) -> str:
        return self._atom.get("hunt_phase", "IDLE")

    # ══════════════════════════════════════════════════════════════════════════
    # NOTIFICATION QUEUE — Things Kevin needs to see (no noise)
    # ══════════════════════════════════════════════════════════════════════════

    def notify_kevin(self, message: str, priority: int = 5, notif_type: str = "inquiry") -> str:
        """
        Add a notification for Kevin. Returns notification ID.
        Priority: 1 (critical) to 10 (low).
        Kevin sees these in a clean tab — no noise, just what needs response.
        """
        nid = f"NOTIF-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        notif = {
            "id":         nid,
            "type":       notif_type,  # inquiry | approval | alert | info
            "message":    message,
            "priority":   priority,
            "created_at": _now(),
            "resolved":   False,
        }
        self._atom.setdefault("notifications", []).append(notif)
        self._dirty = True

        # Also write to notifications/pending/ for file-based pickup
        try:
            if paths and paths.notifications_pending:
                npath = paths.notifications_pending / f"{nid}.json"
                npath.parent.mkdir(parents=True, exist_ok=True)
                npath.write_text(json.dumps(notif, indent=2), encoding="utf-8")
        except Exception as exc:
            log.warning("Could not write notification file: %s", exc)

        log.info("📬 Notification for Kevin [P%d]: %s", priority, message[:60])
        return nid

    def resolve_notification(self, notif_id: str, response: str = "") -> bool:
        """Mark a notification as resolved."""
        for n in self._atom.get("notifications", []):
            if n["id"] == notif_id:
                n["resolved"] = True
                n["resolved_at"] = _now()
                n["response"] = response
                self._dirty = True
                log.info("✅ Notification resolved: %s", notif_id)

                # Remove file
                try:
                    if paths and paths.notifications_pending:
                        fpath = paths.notifications_pending / f"{notif_id}.json"
                        fpath.unlink(missing_ok=True)
                    if paths and paths.notifications_resolved:
                        rpath = paths.notifications_resolved / f"{notif_id}.json"
                        rpath.write_text(json.dumps(n, indent=2), encoding="utf-8")
                except Exception:
                    pass
                return True
        log.warning("Notification not found: %s", notif_id)
        return False

    def pending_notifications(self) -> list[dict]:
        """Get all unresolved notifications, sorted by priority."""
        notifs = [n for n in self._atom.get("notifications", []) if not n.get("resolved")]
        return sorted(notifs, key=lambda x: x.get("priority", 10))

    # ══════════════════════════════════════════════════════════════════════════
    # KNOWLEDGE ATOM REFERENCES
    # ══════════════════════════════════════════════════════════════════════════

    def load_knowledge_refs(self, atom_ids: list[str], category: str = "") -> None:
        """Track which knowledge atoms are active in this session."""
        refs = self._atom.setdefault("active_knowledge_refs", [])
        for aid in atom_ids:
            if aid not in refs:
                refs.append(aid)
        if category:
            cats = self._atom.setdefault("knowledge_categories_loaded", [])
            if category not in cats:
                cats.append(category)
        self._dirty = True

    def clear_knowledge_refs(self) -> None:
        """Clear loaded refs (e.g., when switching tasks)."""
        self._atom["active_knowledge_refs"] = []
        self._atom["knowledge_categories_loaded"] = []
        self._dirty = True

    # ══════════════════════════════════════════════════════════════════════════
    # TRAINING STATE
    # ══════════════════════════════════════════════════════════════════════════

    def start_training(self, module: str, components: list[str] | None = None) -> None:
        """Begin a training module with optional broken-down components."""
        self._atom["training"]["active_module"] = module
        self._atom["training"]["progress_pct"] = 0.0
        self._atom["training"]["current_score"] = 0.0
        self._atom["training"]["components"] = components or []
        self._dirty = True
        log.info("🎯 Training started: %s (%d components)", module, len(components or []))

    def update_training(self, progress: float, score: float) -> None:
        """Update training progress and score."""
        self._atom["training"]["progress_pct"] = min(100.0, max(0.0, progress))
        self._atom["training"]["current_score"] = score
        self._dirty = True

    def complete_training(self) -> None:
        """Complete current training module, archive to history."""
        trn = self._atom["training"]
        if trn["active_module"]:
            trn["history"].append({
                "module": trn["active_module"],
                "score": trn["current_score"],
                "completed_at": _now(),
            })
            trn["history"] = trn["history"][-50:]  # Keep last 50
        trn["active_module"] = None
        trn["progress_pct"] = 0.0
        trn["current_score"] = 0.0
        trn["components"] = []
        self._dirty = True
        log.info("✅ Training module completed")

    # ══════════════════════════════════════════════════════════════════════════
    # EVOLUTION STATE
    # ══════════════════════════════════════════════════════════════════════════

    def start_evolution_cycle(self) -> int:
        """Start a new evolution cycle. Returns cycle number."""
        evo = self._atom["evolution"]
        evo["cycle_number"] += 1
        evo["in_progress"] = True
        evo["sandbox_ready"] = False
        evo["audit_score"] = 0.0
        evo["files_modified"] = []
        self._dirty = True
        log.info("🧬 Evolution cycle %d started", evo["cycle_number"])
        return evo["cycle_number"]

    def update_evolution(self, audit_score: float, files: list[str] | None = None) -> None:
        """Update evolution audit score and modified files."""
        evo = self._atom["evolution"]
        evo["audit_score"] = audit_score
        if files:
            evo["files_modified"] = files
        self._dirty = True

    def complete_evolution(self, migrated: bool = False) -> None:
        """Complete evolution cycle, record trend."""
        evo = self._atom["evolution"]
        evo["in_progress"] = False
        if migrated:
            evo["last_migration"] = _now()
        evo["efficiency_trend"].append({
            "cycle": evo["cycle_number"],
            "score": evo["audit_score"],
            "timestamp": _now(),
        })
        evo["efficiency_trend"] = evo["efficiency_trend"][-100:]
        self._dirty = True
        log.info("✅ Evolution cycle %d complete (score: %.1f, migrated: %s)",
                 evo["cycle_number"], evo["audit_score"], migrated)

    # ══════════════════════════════════════════════════════════════════════════
    # WORK PRIORITY QUEUE — AI always has something to do
    # ══════════════════════════════════════════════════════════════════════════

    def add_work(self, task: str, priority: int = 5, mode: str = "WORK") -> str:
        """Add a task to the work queue. Returns task ID."""
        tid = f"TASK-{int(time.time() * 1000)}-{uuid.uuid4().hex[:4]}"
        item = {
            "id": tid, "task": task, "priority": priority,
            "mode": mode, "created_at": _now(), "status": "pending",
        }
        self._atom.setdefault("work_queue", []).append(item)
        self._dirty = True
        return tid

    def next_work(self) -> dict | None:
        """Get highest priority pending task."""
        pending = [w for w in self._atom.get("work_queue", []) if w.get("status") == "pending"]
        if not pending:
            return None
        return sorted(pending, key=lambda x: x.get("priority", 10))[0]

    def complete_work(self, task_id: str) -> bool:
        """Mark a work item as complete."""
        for w in self._atom.get("work_queue", []):
            if w["id"] == task_id:
                w["status"] = "complete"
                w["completed_at"] = _now()
                self._dirty = True
                return True
        return False

    # ══════════════════════════════════════════════════════════════════════════
    # PROGRAM MANAGEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def set_active_program(self, program: dict) -> None:
        required = {"name", "platform", "scope"}
        if not required.issubset(program.keys()):
            log.error("❌ Program missing fields: %s", required - program.keys())
            return
        program.setdefault("out_of_scope", [])
        program.setdefault("max_bounty", 0.0)
        program.setdefault("allows_automation", True)
        program.setdefault("started_at", _now())
        self._atom["active_program"] = program
        self._dirty = True
        log.info("🎯 Program: %s on %s | %d domains", program["name"], program["platform"], len(program["scope"]))

    def is_in_scope(self, target: str) -> bool:
        program = self._atom.get("active_program")
        if not program:
            log.warning("⚠️ No active program — scope check failed")
            return False
        for pattern in program.get("out_of_scope", []):
            if _domain_matches(target, pattern):
                log.warning("🚫 OUT OF SCOPE: %s", target)
                return False
        for pattern in program.get("scope", []):
            if _domain_matches(target, pattern):
                return True
        log.warning("🚫 NOT IN SCOPE: %s", target)
        return False

    # ══════════════════════════════════════════════════════════════════════════
    # FINDING / REPORT TRACKING
    # ══════════════════════════════════════════════════════════════════════════

    def record_finding(self, severity: str, title: str, confirmed: bool = False) -> str:
        fid = f"FIND-{uuid.uuid4().hex[:8]}"
        if confirmed:
            self._atom["confirmed_findings"] = self._atom.get("confirmed_findings", 0) + 1
            self._atom["pending_findings"] = max(0, self._atom.get("pending_findings", 0) - 1)
        else:
            self._atom["pending_findings"] = self._atom.get("pending_findings", 0) + 1
        self._atom["last_completed_step"] = f"Finding: [{severity.upper()}] {title}"
        self._dirty = True
        log.info("📌 Finding [%s] %s | confirmed=%s | id=%s", severity.upper(), title[:50], confirmed, fid)
        return fid

    def report_ready_for_review(self, report_path: str) -> None:
        self._atom["reports_awaiting_review"] = self._atom.get("reports_awaiting_review", 0) + 1
        self._atom["last_completed_step"] = f"Report drafted: {Path(report_path).name}"
        self._atom["next_step"] = f"Kevin reviews: {Path(report_path).name}"
        self._dirty = True
        self.notify_kevin(f"Report ready for review: {Path(report_path).name}", priority=2, notif_type="approval")

    def report_submitted(self, bounty: float = 0.0) -> None:
        self._atom["reports_submitted"] = self._atom.get("reports_submitted", 0) + 1
        self._atom["reports_awaiting_review"] = max(0, self._atom.get("reports_awaiting_review", 0) - 1)
        self._atom["total_bounty_earned"] = self._atom.get("total_bounty_earned", 0.0) + bounty
        self._dirty = True
        log.info("🏆 Report submitted | bounty=$%.2f | total=$%.2f", bounty, self._atom["total_bounty_earned"])

    # ══════════════════════════════════════════════════════════════════════════
    # KEVIN APPROVAL
    # ══════════════════════════════════════════════════════════════════════════

    def request_kevin_approval(self, action: str) -> None:
        self._atom["kevin_approval_pending"] = True
        self._atom["approval_request"] = action
        self._atom["next_step"] = f"Kevin must approve: {action}"
        self._dirty = True
        self.notify_kevin(f"Approval needed: {action}", priority=1, notif_type="approval")
        log.info("⏸️ AWAITING KEVIN: %s", action)

    def kevin_approved(self, action: str = "") -> None:
        self._atom["kevin_approval_pending"] = False
        self._atom["approval_request"] = None
        self._atom["last_completed_step"] = f"Kevin approved: {action or 'pending action'}"
        self._dirty = True
        log.info("✅ Kevin approved: %s", action)

    # ══════════════════════════════════════════════════════════════════════════
    # CONVERSATION MODE
    # ══════════════════════════════════════════════════════════════════════════

    def kevin_message_received(self) -> None:
        """Track when Kevin sends a message (resets idle timer)."""
        self._atom["conversation"]["last_kevin_msg_at"] = _now()
        self._dirty = True

    def conversation_idle_expired(self) -> bool:
        """Check if Kevin has been idle past the timeout."""
        conv = self._atom.get("conversation", {})
        last = conv.get("last_kevin_msg_at")
        if not last:
            return False
        try:
            last_dt = datetime.fromisoformat(last)
            elapsed = (datetime.now(timezone.utc) - last_dt).total_seconds()
            return elapsed > conv.get("idle_timeout_sec", 300)
        except Exception:
            return False

    @property
    def paused_mode(self) -> str | None:
        """What mode was paused when conversation started."""
        return self._atom.get("conversation", {}).get("paused_mode")

    # ══════════════════════════════════════════════════════════════════════════
    # DREAM LOG
    # ══════════════════════════════════════════════════════════════════════════

    def log_dream(self, scenario: str, insights: list[str]) -> str:
        """Log a dream mode insight."""
        did = f"DREAM-{uuid.uuid4().hex[:8]}"
        self._atom.setdefault("dream_log", []).append({
            "dream_id": did, "scenario": scenario,
            "insights": insights, "timestamp": _now(),
        })
        self._atom["dream_log"] = self._atom["dream_log"][-50:]
        self._dirty = True
        return did

    # ══════════════════════════════════════════════════════════════════════════
    # PEIG SCORING
    # ══════════════════════════════════════════════════════════════════════════

    def record_peig(self, label: str, Q: float) -> None:
        self._atom.setdefault("peig_scores", {})[label] = round(Q, 4)
        scores = list(self._atom["peig_scores"].values())
        self._atom["session_peig_avg"] = round(sum(scores) / len(scores), 4) if scores else 0.0
        self._dirty = True

    # ══════════════════════════════════════════════════════════════════════════
    # CONTEXT RESTORATION PROMPT (for COSMIC-GEMMA amnesia)
    # ══════════════════════════════════════════════════════════════════════════

    def get_restoration_prompt(self) -> str:
        a = self._atom
        program = a.get("active_program") or {}
        evo = a.get("evolution", {})
        trn = a.get("training", {})
        notifs = self.pending_notifications()

        lines = [
            "═══════════════════════════════════════════════════",
            "  CONTEXT RESTORATION — MOS GEN-11",
            f"  Session: {a.get('session_id','')[:16]}",
            "═══════════════════════════════════════════════════",
            f"You are COSMIC-GEMMA, AI co-pilot of Kevin Monette.",
            f"System Mode:      {a.get('system_mode', 'IDLE')}",
            f"Hunt Phase:       {a.get('hunt_phase', 'IDLE')}",
            f"Active Program:   {program.get('name', 'None')} on {program.get('platform', '—')}",
            f"Last completed:   {a.get('last_completed_step', '')}",
            f"Next step:        {a.get('next_step', '')}",
            f"Pending findings: {a.get('pending_findings', 0)}",
            f"Reports pending:  {a.get('reports_awaiting_review', 0)}",
            f"Total earned:     ${a.get('total_bounty_earned', 0.0):.2f}",
            f"Evolution cycle:  {evo.get('cycle_number', 0)} (score: {evo.get('audit_score', 0.0):.1f})",
            f"Training:         {trn.get('active_module') or 'None'} ({trn.get('progress_pct', 0.0):.0f}%)",
        ]
        if notifs:
            lines.append(f"Pending notifications: {len(notifs)}")
            for n in notifs[:5]:
                lines.append(f"  [{n['type']}] P{n['priority']}: {n['message'][:50]}")
        lines += [
            "",
            "Resume your role. Apply PEIG to all actions.",
            "Request Kevin approval for Tier 2+ actions.",
            "═══════════════════════════════════════════════════",
        ]
        return "\n".join(lines)

    # ══════════════════════════════════════════════════════════════════════════
    # PROTOCOL ZERO
    # ══════════════════════════════════════════════════════════════════════════

    async def trigger_protocol_zero(self, reason: str = "Manual trigger") -> None:
        self._atom["system_mode"] = "PROTOCOL_ZERO"
        self._atom["hunt_phase"] = "PROTOCOL_ZERO"
        self._atom["protocol_zero_active"] = True
        self._atom["last_completed_step"] = f"PROTOCOL-ZERO: {reason}"
        self._atom["next_step"] = "Awaiting Kevin's explicit restart"
        self._dirty = True
        await self.force_save()

        alert = (f"🚨 PROTOCOL-ZERO\n  Reason: {reason}\n  Time: {_now()}\n"
                 f"  State: {self._path}\n  Awaiting Kevin.\n")
        print(alert)
        log.critical(alert)

        try:
            alert_path = (paths.logs if paths else Path.home() / "MOS_COSMIC" / "logs") / "alerts.log"
            with open(alert_path, "a") as f:
                f.write(alert + "\n")
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # AUTOSAVE LOOP
    # ══════════════════════════════════════════════════════════════════════════

    async def autosave_loop(self) -> None:
        log.info("💾 Autosave started (interval=%ds)", self.AUTOSAVE_INTERVAL)
        while True:
            try:
                await asyncio.sleep(self.AUTOSAVE_INTERVAL)
                if is_protocol_zero():
                    break
                await self.save()
            except asyncio.CancelledError:
                await self.force_save()
                break

    # ══════════════════════════════════════════════════════════════════════════
    # PROPERTIES
    # ══════════════════════════════════════════════════════════════════════════

    @property
    def atom(self) -> dict:
        return self._atom

    @property
    def session_id(self) -> str:
        return self._atom.get("session_id", "")

    @property
    def is_idle(self) -> bool:
        return self._atom.get("system_mode", "IDLE") == "IDLE"

    @property
    def has_active_program(self) -> bool:
        return self._atom.get("active_program") is not None

    @property
    def pending_approvals(self) -> bool:
        return self._atom.get("kevin_approval_pending", False)

    @property
    def is_sleeping(self) -> bool:
        return self._atom.get("system_mode") == "SLEEP"

    @property
    def in_conversation(self) -> bool:
        return self._atom.get("system_mode") == "CONVERSATION"


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _domain_matches(target: str, pattern: str) -> bool:
    target = target.lower().strip().removeprefix("https://").removeprefix("http://").split("/")[0]
    pattern = pattern.lower().strip()
    if pattern.startswith("*."):
        base = pattern[2:]
        return target == base or target.endswith("." + base)
    return target == pattern


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[ContextManager] = None

def get_context() -> ContextManager:
    """Get global ContextManager singleton. All organs use this."""
    global _instance
    if _instance is None:
        _instance = ContextManager()
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

async def _cli_main() -> None:
    import sys as _sys

    ctx = get_context()
    await ctx.load()

    args = set(_sys.argv[1:])

    if "--announce" in args or not args:
        await ctx.startup_announce()

    if "--dump" in args:
        print(json.dumps(ctx.atom, indent=2))

    if "--restore-prompt" in args:
        print(ctx.get_restoration_prompt())

    if "--notifications" in args:
        notifs = ctx.pending_notifications()
        if notifs:
            print(f"\n📬 {len(notifs)} pending notification(s):\n")
            for n in notifs:
                print(f"  [{n['type']}] P{n['priority']} | {n['message']}")
                print(f"    ID: {n['id']} | Created: {n['created_at']}")
        else:
            print("\n✅ No pending notifications.\n")

    if "--mode" in args:
        idx = _sys.argv.index("--mode")
        if idx + 1 < len(_sys.argv):
            mode = _sys.argv[idx + 1]
            ok = ctx.set_mode(mode, reason="CLI override")
            if ok:
                await ctx.save()
                print(f"✅ Mode → {mode}")
            else:
                print(f"❌ Invalid mode transition to: {mode}")

    if "--reset" in args:
        confirm = input("⚠️ Reset context atom? yes/no: ")
        if confirm.strip().lower() == "yes":
            ctx._atom = _blank_atom()
            ctx._dirty = True
            await ctx.save()
            print("✅ Context reset.")

    if "--work-queue" in args:
        wq = ctx._atom.get("work_queue", [])
        pending = [w for w in wq if w.get("status") == "pending"]
        print(f"\n📋 Work queue: {len(pending)} pending\n")
        for w in pending:
            print(f"  P{w['priority']} | {w['task'][:60]} | {w['mode']}")


if __name__ == "__main__":
    asyncio.run(_cli_main())
