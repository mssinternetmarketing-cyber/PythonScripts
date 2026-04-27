#!/usr/bin/env python3
"""
core/mos_daemon.py — Homeostatic Loop & Mode Manager
MOS GEN-11 | Authority Tier: 2 (process management + mode orchestration)

The daemon is the system's heartbeat. It:
  1. Monitors GPU thermals (throttle at 80°C, P0 at 94°C)
  2. Manages system mode transitions (enforces timeouts, auto-exits)
  3. Ensures AI always has work ("never stop working" fallback)
  4. Monitors agent love scores (P0 if any drop below threshold)
  5. Writes heartbeat to DB every cycle
  6. Logs GPU telemetry for observability
  7. Handles graceful shutdown (SIGINT/SIGTERM → state save → exit)

"Never Stop Working" Logic:
  - If idle and work queue has items → pick highest priority task
  - If idle and no tasks → enter self-evolution or research mode
  - If in conversation and Kevin idle > timeout → resume previous mode
  - If mode timer expired (playground 30min, dream 60min) → exit to IDLE
  - NEVER poke Kevin while he's working. Wait in notifications.

PEIG: P=0.90 E=0.95 I=0.95 G=0.95 Q=0.940 → AUTO-EXECUTE

Rollback: Kill PID, delete mos_daemon.pid, restart
Observable: Every heartbeat, mode change, thermal event logged
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

try:
    from config import (
        cfg, paths, get_logger, verify_not_halted, is_protocol_zero,
        activate_protocol_zero, SystemMode, can_transition, MODE_MAX_DURATION,
    )
    from config.init_db import get_db, audit_log
    log = get_logger("mos_daemon", tier=2)
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [mos_daemon] %(levelname)s %(message)s")
    log = logging.getLogger("mos_daemon")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        base = _BASE; config = _BASE / "config"; logs = _BASE / "logs"
        primary_db = _BASE / "config" / "agents.db"
    class SystemMode:
        IDLE = "IDLE"; WORK = "WORK"; SELF_EVOLUTION = "SELF_EVOLUTION"
        CONVERSATION = "CONVERSATION"; SLEEP = "SLEEP"; PROTOCOL_ZERO = "PROTOCOL_ZERO"
    def verify_not_halted(n=""): return True
    def is_protocol_zero(): return os.environ.get("MOS_KILL_CODE","") == "SOVEREIGN_HALT_7X9K2"
    def activate_protocol_zero(): os.environ["MOS_KILL_CODE"] = "SOVEREIGN_HALT_7X9K2"
    def can_transition(a, b): return True
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass
    MODE_MAX_DURATION = {}

# ── Constants ─────────────────────────────────────────────────────────────────
THERMAL_THROTTLE_C  = int(os.environ.get("MOS_THERMAL_THROTTLE", "80"))
THERMAL_EMERGENCY_C = int(os.environ.get("MOS_THERMAL_EMERGENCY", "94"))
HEARTBEAT_INTERVAL  = int(os.environ.get("MOS_HEARTBEAT_INTERVAL", "10"))
LOVE_THRESHOLD      = 0.70

PID_FILE = paths.config / "mos_daemon.pid"


# ═══════════════════════════════════════════════════════════════════════════════
# PID LOCK
# ═══════════════════════════════════════════════════════════════════════════════

def acquire_pid() -> bool:
    if PID_FILE.exists():
        try:
            existing = int(PID_FILE.read_text().strip())
            os.kill(existing, 0)
            log.warning("Daemon already running (PID %d)", existing)
            return False
        except (ProcessLookupError, PermissionError, ValueError):
            log.info("Stale PID file — reclaiming")
    PID_FILE.write_text(str(os.getpid()))
    log.info("PID acquired: %d", os.getpid())
    return True

def release_pid() -> None:
    PID_FILE.unlink(missing_ok=True)


# ═══════════════════════════════════════════════════════════════════════════════
# GPU TELEMETRY
# ═══════════════════════════════════════════════════════════════════════════════

def gpu_snapshot() -> dict:
    """Read GPU state from nvidia-smi. Returns empty dict if unavailable."""
    try:
        r = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=temperature.gpu,memory.used,memory.free,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode == 0:
            parts = [p.strip() for p in r.stdout.strip().split(",")]
            return {
                "temp_c": int(parts[0]),
                "vram_used_mb": int(parts[1]),
                "vram_free_mb": int(parts[2]),
                "gpu_util_pct": int(parts[3]),
            }
    except Exception:
        pass
    return {}


def thermal_factor(temp_c: int | None) -> float:
    """Returns batch factor: 1.0 (full speed) → 0.0 (emergency halt)."""
    if temp_c is None:
        return 1.0
    if temp_c >= THERMAL_EMERGENCY_C:
        return 0.0
    if temp_c >= THERMAL_THROTTLE_C:
        return max(0.25, 1.0 - (temp_c - THERMAL_THROTTLE_C) /
                   (THERMAL_EMERGENCY_C - THERMAL_THROTTLE_C))
    return 1.0


# ═══════════════════════════════════════════════════════════════════════════════
# DAEMON ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class Daemon:
    """
    Homeostatic loop + mode manager.

    Usage:
        daemon = Daemon()
        await daemon.run()
    """

    def __init__(self):
        self.running = True
        self.iteration = 0

    async def run(self) -> None:
        """Main homeostatic loop."""
        log.info("🚀 Daemon starting | interval=%ds", HEARTBEAT_INTERVAL)

        while self.running:
            if is_protocol_zero():
                log.critical("🚨 PROTOCOL-ZERO detected — daemon halting")
                break

            self.iteration += 1

            # ── 1. GPU Thermal Check ──────────────────────────────────
            gpu = gpu_snapshot()
            temp = gpu.get("temp_c")
            factor = thermal_factor(temp)

            if factor == 0.0 and temp is not None:
                log.critical("⛔ PROTOCOL-ZERO: GPU %d°C >= %d°C", temp, THERMAL_EMERGENCY_C)
                activate_protocol_zero()
                audit_log("PROTOCOL_ZERO", "mos_daemon", "thermal",
                          f"GPU emergency: {temp}°C")
                await self._trigger_protocol_zero(f"GPU thermal emergency: {temp}°C")
                break

            if factor < 1.0 and temp:
                log.warning("🌡️ Thermal throttle: %d°C → factor %.2f", temp, factor)

            # ── 2. Write Heartbeat ────────────────────────────────────
            self._write_heartbeat(gpu, factor)

            # ── 3. Mode Management ────────────────────────────────────
            await self._manage_modes()

            # ── 4. Agent Love Score Check (every 60s) ─────────────────
            if self.iteration % 6 == 0:
                self._check_agent_health()

            # ── 5. "Never Stop Working" Check ─────────────────────────
            if self.iteration % 3 == 0:
                await self._ensure_productive()

            # ── 6. GPU Telemetry Log (every 60s) ──────────────────────
            if self.iteration % 6 == 0 and gpu:
                self._log_telemetry(gpu, factor)

            await asyncio.sleep(HEARTBEAT_INTERVAL)

        log.info("Daemon exited after %d iterations", self.iteration)

    # ══════════════════════════════════════════════════════════════════════════
    # MODE MANAGEMENT
    # ══════════════════════════════════════════════════════════════════════════

    async def _manage_modes(self) -> None:
        """Check mode timeouts, conversation idle, auto-transitions."""
        try:
            from core.mos_context import get_context
            ctx = get_context()
            if not ctx._loaded:
                await ctx.load()

            mode = ctx.mode

            # Check mode timeout (playground=30min, dream=60min)
            if ctx.mode_expired():
                log.info("⏰ Mode %s expired — returning to IDLE", mode)
                ctx.set_mode("IDLE", reason=f"{mode} timeout expired")
                await ctx.save()

            # Conversation idle check
            if mode == "CONVERSATION" and ctx.conversation_idle_expired():
                paused = ctx.paused_mode
                if paused and paused != "CONVERSATION":
                    log.info("💤 Kevin idle in conversation — resuming %s", paused)
                    ctx.set_mode(paused, reason="Kevin idle timeout in conversation")
                else:
                    log.info("💤 Kevin idle in conversation — going to IDLE")
                    ctx.set_mode("IDLE", reason="Kevin idle timeout")
                await ctx.save()

        except ImportError:
            pass
        except Exception as exc:
            log.warning("Mode management error: %s", exc)

    # ══════════════════════════════════════════════════════════════════════════
    # "NEVER STOP WORKING"
    # ══════════════════════════════════════════════════════════════════════════

    async def _ensure_productive(self) -> None:
        """If the system is idle, find something productive to do."""
        try:
            from core.mos_context import get_context
            ctx = get_context()
            if not ctx._loaded:
                await ctx.load()

            mode = ctx.mode

            # Only intervene if truly IDLE
            if mode != "IDLE":
                return

            # Check work queue first
            next_task = ctx.next_work()
            if next_task:
                target_mode = next_task.get("mode", "WORK")
                log.info("📋 Work queue has tasks — activating %s: %s",
                         target_mode, next_task.get("task", "")[:50])
                ctx.set_mode(target_mode, reason=f"Work queue: {next_task.get('task', '')[:40]}")
                await ctx.save()
                return

            # Check if pending notifications need attention
            notif_count = len(ctx.pending_notifications())
            if notif_count > 0:
                # Don't switch modes — just stay available for Kevin
                return

            # Nothing to do — consider self-evolution
            # Only auto-enter self-evolution during extended idle (>5 min)
            elapsed = ctx.mode_elapsed_seconds()
            if elapsed > 300:  # 5 minutes idle
                log.info("🧬 Extended idle (%.0fs) — entering SELF_EVOLUTION", elapsed)
                ctx.set_mode("SELF_EVOLUTION", reason="Extended idle — autonomous improvement")
                await ctx.save()

        except ImportError:
            pass
        except Exception as exc:
            log.warning("Productivity check error: %s", exc)

    # ══════════════════════════════════════════════════════════════════════════
    # AGENT HEALTH
    # ══════════════════════════════════════════════════════════════════════════

    def _check_agent_health(self) -> None:
        """Check agent love scores. P0 if any below threshold."""
        try:
            conn = get_db(readonly=True)
            if not conn:
                return
            rows = conn.execute(
                "SELECT id, status, love_score FROM agents ORDER BY id"
            ).fetchall()
            conn.close()

            for row in rows:
                aid = row["id"] if hasattr(row, "keys") else row[0]
                love = row["love_score"] if hasattr(row, "keys") else row[2]
                if love is not None and love < LOVE_THRESHOLD:
                    log.critical("⛔ P0 risk: agent '%s' love=%.3f < %.2f",
                                 aid, love, LOVE_THRESHOLD)
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # HEARTBEAT + TELEMETRY
    # ══════════════════════════════════════════════════════════════════════════

    def _write_heartbeat(self, gpu: dict, factor: float) -> None:
        try:
            conn = get_db()
            if not conn:
                return
            conn.execute(
                "UPDATE agents SET heartbeat=?, last_seen=CURRENT_TIMESTAMP WHERE id='omega'",
                (time.time(),),
            )
            conn.commit()
            conn.close()
        except Exception:
            pass

    def _log_telemetry(self, gpu: dict, factor: float) -> None:
        try:
            conn = get_db()
            if not conn:
                return
            conn.execute("""
                INSERT INTO telemetry_stream (vram_free_mb, vram_used_mb, gpu_temp_c, gpu_util_pct, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (gpu.get("vram_free_mb"), gpu.get("vram_used_mb"),
                  gpu.get("temp_c"), gpu.get("gpu_util_pct"), time.time()))
            conn.commit()
            conn.close()
        except Exception:
            pass

        audit_log("GPU_SNAPSHOT", "mos_daemon", "telemetry",
                  f"temp={gpu.get('temp_c','?')}°C factor={factor:.2f} "
                  f"vram={gpu.get('vram_used_mb','?')}/{gpu.get('vram_free_mb','?')}MB")

    # ══════════════════════════════════════════════════════════════════════════
    # PROTOCOL ZERO
    # ══════════════════════════════════════════════════════════════════════════

    async def _trigger_protocol_zero(self, reason: str) -> None:
        self.running = False
        try:
            from core.mos_context import get_context
            ctx = get_context()
            await ctx.trigger_protocol_zero(reason)
        except Exception:
            pass

        try:
            from core.mos_notifications import get_notifications
            get_notifications().create(
                f"PROTOCOL-ZERO: {reason}",
                notif_type="alert", priority=1, source_organ="mos_daemon",
            )
        except Exception:
            pass

    def stop(self) -> None:
        """Signal the daemon to stop."""
        self.running = False


# ═══════════════════════════════════════════════════════════════════════════════
# HEALTH CHECK (pre-flight)
# ═══════════════════════════════════════════════════════════════════════════════

def health_check() -> bool:
    """Pre-flight system health check."""
    log.info("🧪 Pre-flight health check")
    ok = True

    checks = [
        ("DB", paths.primary_db.exists()),
        ("Config", paths.config.exists()),
        ("Logs", paths.logs.exists()),
    ]

    for label, condition in checks:
        icon = "✅" if condition else "❌"
        log.info("  %s %s", icon, label)
        ok = ok and condition

    gpu = gpu_snapshot()
    if gpu:
        t = gpu["temp_c"]
        icon = "✅" if t < THERMAL_THROTTLE_C else ("⚠️" if t < THERMAL_EMERGENCY_C else "🚨")
        log.info("  %s GPU: %d°C | VRAM %d/%dMB | Util %d%%",
                 icon, t, gpu["vram_used_mb"], gpu["vram_free_mb"], gpu["gpu_util_pct"])
    else:
        log.info("  ⚠️ GPU: nvidia-smi unavailable")

    return ok


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

async def run_daemon() -> None:
    """Full daemon startup: health check → PID lock → homeostatic loop."""
    if not health_check():
        log.error("Health check failed — aborting")
        return

    if not acquire_pid():
        return

    daemon = Daemon()

    # Signal handlers
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, daemon.stop)

    try:
        await daemon.run()
    except Exception as exc:
        log.critical("Unhandled exception: %s", exc, exc_info=True)
    finally:
        release_pid()

        # Save context state
        try:
            from core.mos_context import get_context
            ctx = get_context()
            await ctx.force_save()
        except Exception:
            pass

        # Save engine state
        try:
            from core.mos_model_runner import get_engine, StatePersistence
            StatePersistence.save(get_engine())
        except Exception:
            pass

        log.info("🛑 Daemon shutdown complete")


if __name__ == "__main__":
    if "--health" in sys.argv:
        health_check()
    else:
        asyncio.run(run_daemon())
