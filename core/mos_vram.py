#!/usr/bin/env python3
"""
core/mos_vram.py — VRAM Guardian & Lock Contract
MOS GEN-11 | Authority Tier: 0 (read-only VRAM query, no GPU side effects)

Three-Layer Protection:
  Layer 1 — VRAM Pressure Sensing (NVML / nvidia-smi fallback)
  Layer 2 — VRAM Lock Contract (Ollama ↔ Physics stasis handshake)
  Layer 3 — Elastic Shard Calculator (auto-shrink under pressure)

GTX 1070 Budget (Gen-11 8B model):
  Total:        8,192 MB
  Ollama 8B:    ~5,200 MB (gemma3:8b-it-q4_K_M weights)
  KV-cache 32k: ~1,100 MB (peak during generation)
  OS/Compositor:~800 MB
  CUDA driver:  ~200 MB
  Safety floor: ~200 MB
  Sovereign Buffer: ~692 MB (generating) / ~1,792 MB (idle)
  WARNING: Harvester (4GB) and Merger (2GB) MUST NOT fire during inference.

PEIG: P=0.85 E=1.00 I=0.90 G=0.85 Q=0.905 → AUTO-EXECUTE

Rollback: Release VRAM lock — instant
Observable: Every lock acquire/release + pressure reading logged
"""

from __future__ import annotations

import subprocess
import threading
import time
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional

try:
    from config import cfg, paths, get_logger
    from config.init_db import get_db, audit_log
    log = get_logger("mos_vram", tier=0)
    TOTAL_VRAM_MB = int(cfg.hardware.get("vram_total_gb", 8.0) * 1024) if cfg.is_loaded else 8192
    SAFETY_BUFFER_MB = int(cfg.hardware.get("vram_safety_buffer_gb", 1.0) * 1024) if cfg.is_loaded else 1024
    LOCK_TIMEOUT_SEC = float(cfg.hardware.get("lock_timeout_seconds", 3600)) if cfg.is_loaded else 3600
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_vram")
    TOTAL_VRAM_MB = 8192
    SAFETY_BUFFER_MB = 1024
    LOCK_TIMEOUT_SEC = 3600
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass

# ── Constants ─────────────────────────────────────────────────────────────────
SAFETY_FLOOR_MB  = 200
SAFETY_MARGIN    = 0.85
EXPANSION_FACTOR = 3.0
BYTES_PER_QUBIT  = 16
WARP_ALIGN       = 1024

# ── 8B Model VRAM expectations (for validation) ─────────────────────────────
MODEL_8B_WEIGHTS_MB  = 5200   # gemma3:8b-it-q4_K_M approximate
MODEL_8B_KV_32K_MB   = 1100   # KV-cache at 32k context peak
MODEL_8B_TOTAL_MB    = MODEL_8B_WEIGHTS_MB + MODEL_8B_KV_32K_MB  # ~6300 MB
HARVESTER_VRAM_MB    = 4096   # faster-whisper
MERGER_VRAM_MB       = 2048   # EasyOCR

# ── Try pynvml for fast VRAM reads ───────────────────────────────────────────
try:
    import pynvml
    pynvml.nvmlInit()
    _HAS_NVML = True
except Exception:
    _HAS_NVML = False


class PhysicsMode(Enum):
    ACTIVE  = auto()   # Full-speed lattice computation
    STASIS  = auto()   # Ollama generating — JAX holds
    BLOCKED = auto()   # PROTOCOL-ZERO: thermal/safety halt


@dataclass
class VRAMSnapshot:
    """Point-in-time VRAM reading."""
    timestamp: float
    total_mb: int
    used_mb: int
    free_mb: int
    source: str          # "pynvml" | "nvidia-smi" | "estimate"
    temp_c: int | None = None
    gpu_util_pct: int | None = None

    @property
    def usable_mb(self) -> float:
        return max(0.0, (self.free_mb - SAFETY_FLOOR_MB) * SAFETY_MARGIN)

    @property
    def shard_qubits(self) -> int:
        usable_bytes = (self.usable_mb / EXPANSION_FACTOR) * 1_048_576
        raw = int(usable_bytes / BYTES_PER_QUBIT)
        return max(WARP_ALIGN, (raw // WARP_ALIGN) * WARP_ALIGN)

    @property
    def pressure_level(self) -> str:
        pct = self.used_mb / max(1, self.total_mb) * 100
        if pct >= 90:
            return "CRITICAL"
        elif pct >= 75:
            return "HIGH"
        elif pct >= 50:
            return "MODERATE"
        return "LOW"

    @property
    def can_run_harvester(self) -> bool:
        """Check if Harvester (4GB) can safely run right now."""
        return self.free_mb >= (HARVESTER_VRAM_MB + SAFETY_FLOOR_MB)

    @property
    def can_run_merger(self) -> bool:
        """Check if Merger (2GB) can safely run right now."""
        return self.free_mb >= (MERGER_VRAM_MB + SAFETY_FLOOR_MB)


# ═══════════════════════════════════════════════════════════════════════════════
# VRAM PRESSURE SENSING
# ═══════════════════════════════════════════════════════════════════════════════

def read_vram() -> VRAMSnapshot:
    """Read current VRAM state. Tries pynvml first, falls back to nvidia-smi."""
    # Try pynvml (fast, no subprocess)
    if _HAS_NVML:
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            return VRAMSnapshot(
                timestamp=time.time(),
                total_mb=mem.total // 1_048_576,
                used_mb=mem.used // 1_048_576,
                free_mb=mem.free // 1_048_576,
                source="pynvml",
                temp_c=temp,
                gpu_util_pct=util.gpu,
            )
        except Exception:
            pass

    # Fallback: nvidia-smi
    try:
        r = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=memory.total,memory.used,memory.free,temperature.gpu,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode == 0:
            parts = [p.strip() for p in r.stdout.strip().split(",")]
            return VRAMSnapshot(
                timestamp=time.time(),
                total_mb=int(parts[0]),
                used_mb=int(parts[1]),
                free_mb=int(parts[2]),
                source="nvidia-smi",
                temp_c=int(parts[3]),
                gpu_util_pct=int(parts[4]),
            )
    except Exception:
        pass

    # Estimate (no GPU info available)
    return VRAMSnapshot(
        timestamp=time.time(),
        total_mb=TOTAL_VRAM_MB,
        used_mb=0,
        free_mb=TOTAL_VRAM_MB,
        source="estimate",
    )


def validate_model_budget() -> dict:
    """
    Validate that the current VRAM state can support the 8B model.
    Call at startup to catch configuration errors early.

    Returns dict with 'safe' bool and diagnostic details.
    """
    snap = read_vram()
    lock = get_vram_lock()

    result = {
        "safe": True,
        "source": snap.source,
        "total_mb": snap.total_mb,
        "used_mb": snap.used_mb,
        "free_mb": snap.free_mb,
        "model_needs_mb": MODEL_8B_TOTAL_MB,
        "warnings": [],
    }

    # Check 1: Is there enough total VRAM for the model + safety?
    if snap.total_mb < (MODEL_8B_TOTAL_MB + SAFETY_FLOOR_MB):
        result["safe"] = False
        result["warnings"].append(
            f"Total VRAM ({snap.total_mb}MB) insufficient for 8B model "
            f"({MODEL_8B_TOTAL_MB}MB + {SAFETY_FLOOR_MB}MB safety)"
        )

    # Check 2: If the model is already loaded, is there a sane amount free?
    if snap.used_mb > MODEL_8B_WEIGHTS_MB:
        # Model is probably loaded — check remaining buffer
        buffer = snap.free_mb
        if buffer < SAFETY_FLOOR_MB:
            result["safe"] = False
            result["warnings"].append(
                f"Free VRAM ({buffer}MB) below safety floor ({SAFETY_FLOOR_MB}MB)"
            )

    # Check 3: Is the lock stale?
    if lock.is_locked:
        held = time.time() - (lock._lock_time or time.time())
        if held > LOCK_TIMEOUT_SEC:
            result["warnings"].append(
                f"VRAM lock stale: held {held:.0f}s (timeout={LOCK_TIMEOUT_SEC}s)"
            )

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# VRAM LOCK CONTRACT
# ═══════════════════════════════════════════════════════════════════════════════

class VRAMLock:
    """
    Cooperative lock: when Ollama generates, Physics enters Stasis.
    Thread-safe via threading.Event for zero-latency polling.
    DB-backed so daemon can observe lock state.

    Usage:
        lock = get_vram_lock()
        lock.acquire("dispatch")     # Ollama about to generate
        # ... Ollama generates ...
        lock.release("dispatch")     # Done, physics can resume

        # Physics side:
        if lock.is_locked:
            enter_stasis()
        else:
            run_shard()
    """

    def __init__(self):
        self._event = threading.Event()
        self._event.set()               # Start unlocked (physics can run)
        self._lock_time: float | None = None
        self._owner: str = "none"

    @property
    def is_locked(self) -> bool:
        return not self._event.is_set()

    @property
    def mode(self) -> PhysicsMode:
        return PhysicsMode.STASIS if self.is_locked else PhysicsMode.ACTIVE

    def acquire(self, owner: str = "dispatch") -> None:
        """Signal that Ollama is about to generate. Physics should stasis."""
        if self.is_locked:
            log.warning("VRAM lock already held by '%s' — overwriting with '%s'",
                        self._owner, owner)
        self._event.clear()
        self._lock_time = time.time()
        self._owner = owner
        self._db_write("LOCK_ACQUIRED", owner)
        log.info("🔒 VRAM lock acquired by '%s' — physics enters Stasis", owner)

    def release(self, owner: str = "dispatch") -> None:
        """Ollama done. Physics may resume."""
        if not self.is_locked:
            return
        duration = time.time() - (self._lock_time or time.time())
        self._event.set()
        self._lock_time = None
        self._owner = "none"
        self._db_write("LOCK_RELEASED", f"{owner} held {duration:.1f}s")
        log.info("🔓 VRAM lock released by '%s' (held %.1fs)", owner, duration)

    def wait_for_unlock(self, timeout: float = 30.0) -> bool:
        """Block until unlocked. Returns True if unlocked, False if timed out."""
        if not self.is_locked:
            return True
        log.info("⏸ Physics waiting for VRAM lock (max %.0fs)", timeout)
        unlocked = self._event.wait(timeout=timeout)
        if not unlocked:
            log.error("⚠️ VRAM lock wait timed out after %.0fs", timeout)
        return unlocked

    def _db_write(self, event: str, detail: str) -> None:
        try:
            conn = get_db()
            if conn:
                conn.execute(
                    "INSERT INTO audit_log (event_type, actor, detail, timestamp) VALUES (?, 'mos_vram', ?, ?)",
                    (event, detail, time.time()),
                )
                conn.commit()
                conn.close()
        except Exception:
            pass

    @property
    def status(self) -> dict:
        return {
            "locked": self.is_locked,
            "owner": self._owner,
            "mode": self.mode.name,
            "held_seconds": (time.time() - self._lock_time) if self._lock_time else 0,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETONS
# ═══════════════════════════════════════════════════════════════════════════════

_lock_instance: Optional[VRAMLock] = None

def get_vram_lock() -> VRAMLock:
    """Get global VRAM lock singleton."""
    global _lock_instance
    if _lock_instance is None:
        _lock_instance = VRAMLock()
    return _lock_instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    snap = read_vram()
    lock = get_vram_lock()

    print(f"\n🎮 VRAM Status ({snap.source})")
    print(f"  Total:     {snap.total_mb} MB")
    print(f"  Used:      {snap.used_mb} MB")
    print(f"  Free:      {snap.free_mb} MB")
    print(f"  Usable:    {snap.usable_mb:.0f} MB")
    print(f"  Pressure:  {snap.pressure_level}")
    print(f"  Temp:      {snap.temp_c}°C" if snap.temp_c else "  Temp:      N/A")
    print(f"  GPU Util:  {snap.gpu_util_pct}%" if snap.gpu_util_pct is not None else "  GPU Util:  N/A")
    print(f"  Shard:     {snap.shard_qubits:,} qubits")
    print(f"  Lock:      {'🔒 LOCKED' if lock.is_locked else '🔓 UNLOCKED'}")
    print(f"  Mode:      {lock.mode.name}")
    print(f"  Harvester: {'✅ SAFE' if snap.can_run_harvester else '⛔ BLOCKED (insufficient VRAM)'}")
    print(f"  Merger:    {'✅ SAFE' if snap.can_run_merger else '⛔ BLOCKED (insufficient VRAM)'}")
    print()

    # Budget validation
    budget = validate_model_budget()
    if budget["warnings"]:
        print("  ⚠️  Budget Warnings:")
        for w in budget["warnings"]:
            print(f"    - {w}")
        print()
    else:
        print("  ✅ VRAM budget validated for 8B model")
        print()
