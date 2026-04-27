#!/usr/bin/env python3
"""
core/mos_model_runner.py — Sovereign Cognitive Engine (Ollama Bridge)
MOS GEN-11 | Authority Tier: 2 (AI generation + system health management)

Architecture: Dormant Orchestrator · Health Sentinel · Sanity Nurse · Resurrection

Gen-11 Context Scaling (VRAM-Calibrated, Sleep/Wake Safe):

  THREE INNOVATIONS:

  1. VRAM Calibration — Model VRAM cost is MEASURED after first load,
     not estimated from a constant. Persisted to disk across restarts.

  2. Sleep/Wake Safety Cycle — When context needs to GROW beyond what
     was allocated at model load time, the engine:
       a) Saves current conversation state
       b) Unloads the model (sleep)
       c) Reloads with the new, larger context allocation (wake)
       d) Restores conversation state
     This prevents the zombie-on-grow failure mode entirely.
     Shrinking context is ALWAYS safe — no reload needed.

  3. Context Condensation — When VRAM pressure forces a smaller context
     window, history is not dumbly truncated. Instead, older messages
     are condensed into a high-density summary that preserves critical
     information (active target, findings, current phase) in fewer tokens.
     This means a 4k window carries more intelligence than a naive 16k
     window full of verbose exchanges.

  The model tracks its `loaded_ctx` — the num_ctx it was actually loaded
  with. The policy computes the `desired_ctx` from VRAM. Three cases:
    - desired <= loaded: Pass desired in options. Safe, instant.
    - desired > loaded but <= CTX_CEILING: Sleep/wake with new ctx.
    - desired > CTX_CEILING: Clamp to ceiling. Never exceed modelfile.

PEIG: P=1.00 E=0.75 I=1.00 G=1.00 Q=0.925 → AUTO-EXECUTE

Rollback: Kill Ollama → restart → state restores from persistence
Observable: calibration, tier shifts, sleep/wake cycles, condensation all logged
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Optional

# ── Config imports ────────────────────────────────────────────────────────────
try:
    from config import cfg, paths, get_logger, verify_not_halted, is_protocol_zero
    from config.init_db import audit_log
    log = get_logger("mos_model_runner", tier=2)
    MODEL_NAME = os.environ.get("MOS_MODEL", "cosmic-gemma:latest")
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [mos_model_runner] %(levelname)s %(message)s")
    log = logging.getLogger("mos_model_runner")
    MODEL_NAME = os.environ.get("MOS_MODEL", "cosmic-gemma:latest")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        base = _BASE; config = _BASE / "config"; logs = _BASE / "logs"
    def verify_not_halted(n=""): return True
    def is_protocol_zero(): return os.environ.get("MOS_KILL_CODE","") == "SOVEREIGN_HALT_7X9K2"
    def audit_log(*a, **kw): pass

try:
    import ollama
    _HAS_OLLAMA = True
except ImportError:
    _HAS_OLLAMA = False
    log.warning("⚠️ ollama not installed — stub mode")

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False

os.environ.setdefault("XLA_PYTHON_CLIENT_PREALLOCATE", "false")
os.environ.setdefault("XLA_PYTHON_CLIENT_MEM_FRACTION", "0.30")

SAFETY_TIMEOUT       = float(os.environ.get("MOS_SAFETY_TIMEOUT", "120"))
HEALTH_PROBE_TIMEOUT = float(os.environ.get("MOS_HEALTH_TIMEOUT", "10"))
MAX_RESURRECT_TIERS  = int(os.environ.get("MOS_MAX_RESURRECT", "5"))
HEALTH_CACHE_SEC     = float(os.environ.get("MOS_HEALTH_CACHE", "30"))
CALIBRATION_FILE     = paths.config / "vram_calibration.json"


# ═══════════════════════════════════════════════════════════════════════════════
# AI STATE MACHINE
# ═══════════════════════════════════════════════════════════════════════════════

class AIState(Enum):
    UNKNOWN = auto(); HEALTHY = auto(); AMNESIA = auto()
    UNRESPONSIVE = auto(); ZOMBIE = auto(); GHOST = auto()
    RESURRECTING = auto(); QUARANTINED = auto()
    SLEEPING = auto()  # Model unloaded for context resize


# ═══════════════════════════════════════════════════════════════════════════════
# VRAM READING
# ═══════════════════════════════════════════════════════════════════════════════

def _read_vram() -> tuple[int, int, int]:
    """Returns (total_mb, used_mb, free_mb)."""
    try:
        from core.mos_vram import read_vram
        s = read_vram()
        return s.total_mb, s.used_mb, s.free_mb
    except ImportError:
        pass
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total,memory.used,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3)
        if r.returncode == 0:
            p = [int(x.strip()) for x in r.stdout.strip().split(",")]
            return p[0], p[1], p[2]
    except Exception:
        pass
    return 8192, 0, 8192


# ═══════════════════════════════════════════════════════════════════════════════
# ADAPTIVE CONTEXT POLICY
# ═══════════════════════════════════════════════════════════════════════════════

class ContextTier(Enum):
    FLOOR = "FLOOR"; CRUISE = "CRUISE"; CEILING = "CEILING"


@dataclass
class ContextBudget:
    max_history_tokens: int
    system_prompt_reserve: int
    total_model_ctx: int
    tier: ContextTier
    free_vram_mb: int
    kv_cache_mb: float
    headroom_mb: float
    calibrated: bool
    requires_reload: bool       # True if ctx > loaded_ctx (needs sleep/wake)
    timestamp: float = field(default_factory=time.time)


@dataclass
class VRAMCalibration:
    model_name: str
    measured_weight_mb: int
    vram_before_mb: int
    vram_after_mb: int
    total_vram_mb: int
    measured_at: float
    source: str

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict) -> VRAMCalibration:
        return cls(**d)


class AdaptiveContextPolicy:
    """
    VRAM-calibrated context policy with reload-awareness.

    After calibration, per-task budget is: read free VRAM → subtract
    safety floor → convert to tokens. The policy also tracks what
    num_ctx the model was loaded with (loaded_ctx) and flags when
    a reload is needed (desired > loaded).
    """

    KV_MB_PER_1K_TOKENS  = 35.0
    FALLBACK_WEIGHT_MB   = 5200
    SAFETY_FLOOR_MB      = 200
    CTX_FLOOR            = 2048
    CTX_CEILING          = 32768
    SYS_PROMPT_RESERVE   = 4096
    SYS_PROMPT_MAX       = 8192
    _CACHE_TTL_SEC       = 10.0

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        self.calibration: Optional[VRAMCalibration] = None
        self.loaded_ctx: int = 0  # num_ctx the model was last loaded with
        self._cached: Optional[ContextBudget] = None
        self._cache_time: float = 0.0
        self._load_calibration()

    # ── Calibration ───────────────────────────────────────────────────────

    def calibrate(self, vram_before_free_mb: Optional[int] = None) -> VRAMCalibration:
        total, used, free = _read_vram()
        if vram_before_free_mb is not None:
            weight = vram_before_free_mb - free
        else:
            weight = max(0, used - 1000)

        if weight < 1000 or weight > 7500:
            log.warning("📐 Calibration: %dMB outside sane range, using fallback", weight)
            weight = self.FALLBACK_WEIGHT_MB
            source = "estimate"
        else:
            source = "live_calibration"
            log.info("📐 Calibrated: model=%dMB (before=%s after_free=%d)",
                     weight, vram_before_free_mb or "N/A", free)

        self.calibration = VRAMCalibration(
            model_name=self.model_name, measured_weight_mb=weight,
            vram_before_mb=vram_before_free_mb or 0, vram_after_mb=free,
            total_vram_mb=total, measured_at=time.time(), source=source)
        self._save_calibration()
        self._cache_time = 0.0
        audit_log("VRAM_CALIBRATION", "mos_model_runner", self.model_name,
                  f"weight={weight}MB source={source}")
        return self.calibration

    def _load_calibration(self) -> None:
        try:
            if CALIBRATION_FILE.exists():
                d = json.loads(CALIBRATION_FILE.read_text())
                cal = VRAMCalibration.from_dict(d)
                if cal.model_name == self.model_name:
                    cal.source = "persisted"
                    self.calibration = cal
                    log.info("📐 Loaded calibration: model=%dMB", cal.measured_weight_mb)
        except Exception:
            pass

    def _save_calibration(self) -> None:
        if not self.calibration:
            return
        try:
            tmp = CALIBRATION_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.calibration.to_dict(), indent=2))
            tmp.rename(CALIBRATION_FILE)
        except Exception as exc:
            log.warning("Calibration save failed: %s", exc)

    @property
    def is_calibrated(self) -> bool:
        return self.calibration is not None and self.calibration.source != "estimate"

    def set_loaded_ctx(self, ctx: int) -> None:
        """Record what num_ctx the model was loaded with."""
        self.loaded_ctx = ctx
        self._cache_time = 0.0
        log.info("📐 Model loaded with num_ctx=%d", ctx)

    # ── Budget computation ────────────────────────────────────────────────

    def compute_budget(self, force: bool = False) -> ContextBudget:
        now = time.time()
        if not force and self._cached and (now - self._cache_time) < self._CACHE_TTL_SEC:
            return self._cached

        _, used, free = _read_vram()

        if self.is_calibrated or used > self.FALLBACK_WEIGHT_MB:
            kv_budget = free - self.SAFETY_FLOOR_MB
        else:
            kv_budget = free - self.FALLBACK_WEIGHT_MB - self.SAFETY_FLOOR_MB

        kv_budget = max(0.0, kv_budget)
        desired_ctx = int((kv_budget / self.KV_MB_PER_1K_TOKENS) * 1024)
        desired_ctx = max(self.CTX_FLOOR, min(self.CTX_CEILING, desired_ctx))

        # Determine if reload is needed
        requires_reload = (self.loaded_ctx > 0 and desired_ctx > self.loaded_ctx)

        if desired_ctx <= self.CTX_FLOOR:
            tier = ContextTier.FLOOR
        elif desired_ctx >= self.CTX_CEILING:
            tier = ContextTier.CEILING
        else:
            tier = ContextTier.CRUISE

        if tier == ContextTier.FLOOR:
            sys_res = min(self.SYS_PROMPT_RESERVE, desired_ctx // 2)
        elif tier == ContextTier.CEILING:
            sys_res = self.SYS_PROMPT_MAX
        else:
            sys_res = self.SYS_PROMPT_RESERVE

        history_tokens = max(512, desired_ctx - sys_res)
        actual_kv = (desired_ctx / 1024) * self.KV_MB_PER_1K_TOKENS
        headroom = kv_budget - actual_kv

        budget = ContextBudget(
            max_history_tokens=history_tokens, system_prompt_reserve=sys_res,
            total_model_ctx=desired_ctx, tier=tier, free_vram_mb=free,
            kv_cache_mb=round(actual_kv, 1), headroom_mb=round(headroom, 1),
            calibrated=self.is_calibrated, requires_reload=requires_reload)

        if self._cached and self._cached.tier != tier:
            log.info("📐 Tier: %s→%s (free=%dMB ctx=%d reload=%s)",
                     self._cached.tier.value, tier.value, free, desired_ctx, requires_reload)
            audit_log("CONTEXT_TIER_SHIFT", "mos_model_runner",
                      f"{self._cached.tier.value}->{tier.value}",
                      f"ctx={desired_ctx} reload={requires_reload}")

        self._cached = budget
        self._cache_time = now
        return budget

    @property
    def current_budget(self) -> ContextBudget:
        return self.compute_budget()

    def summary(self) -> str:
        b = self.current_budget
        cal = "cal" if b.calibrated else "est"
        rld = " RELOAD" if b.requires_reload else ""
        return (f"Tier={b.tier.value} Hist={b.max_history_tokens} "
                f"Ctx={b.total_model_ctx} KV~{b.kv_cache_mb}MB "
                f"Free={b.free_vram_mb}MB [{cal}]{rld}")


# ═══════════════════════════════════════════════════════════════════════════════
# CONTEXT ENGINE — Dynamic History with Condensation
# ═══════════════════════════════════════════════════════════════════════════════

class ContextEngine:
    """
    VRAM-aware conversation history with intelligent condensation.

    When the context window shrinks due to VRAM pressure, older messages
    are condensed into a high-density summary rather than dropped.
    The summary preserves: active target, hunt phase, key findings,
    and any decisions made. This means a 4k window under pressure
    carries more useful information than a naive 16k window.
    """

    def __init__(self, policy: Optional[AdaptiveContextPolicy] = None):
        self.policy = policy or AdaptiveContextPolicy()
        self.history: deque[dict] = deque(maxlen=200)
        self.system_prompt = ""
        self._hash = ""
        self._last_budget: Optional[ContextBudget] = None
        self._condensed_summary: str = ""  # High-density digest of pruned history

    @property
    def max_tokens(self) -> int:
        return self.policy.current_budget.max_history_tokens

    @property
    def last_budget(self) -> Optional[ContextBudget]:
        return self._last_budget

    def add(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        self._hash = hashlib.md5(json.dumps(list(self.history)).encode()).hexdigest()[:8]

    def set_system_prompt(self, prompt: str) -> None:
        self.system_prompt = prompt

    def get_messages(self, force_budget_refresh: bool = False) -> list[dict]:
        """
        Build message list dynamically sized to current VRAM.

        If messages must be pruned, the pruned portion is condensed into
        a summary message injected after the system prompt. This preserves
        continuity without consuming the full token budget.
        """
        budget = self.policy.compute_budget(force=force_budget_refresh)
        self._last_budget = budget

        msgs = []
        if self.system_prompt:
            msgs.append({"role": "system", "content": self.system_prompt})

        history_list = list(self.history)
        if not history_list:
            return msgs

        # Walk backwards from newest, accumulate what fits
        char_budget = budget.max_history_tokens * 4
        included = []
        total_chars = 0

        for msg in reversed(history_list):
            c = len(msg["content"])
            if total_chars + c > char_budget:
                break
            included.append(msg)
            total_chars += c

        included.reverse()
        pruned_count = len(history_list) - len(included)

        # If we pruned messages, condense them into a summary
        if pruned_count > 0:
            pruned_msgs = history_list[:pruned_count]
            summary = self._condense(pruned_msgs, budget)
            if summary:
                # Insert condensed context after system prompt, before recent history
                msgs.append({"role": "system", "content": summary})

        msgs.extend(included)
        return msgs

    def _condense(self, pruned_messages: list[dict], budget: ContextBudget) -> str:
        """
        Condense pruned history into a high-density summary.

        Strategy: Extract the highest-value signals from pruned messages
        and compress them into a structured context note. This is NOT
        an LLM summarization (that would cost a generation) — it's a
        deterministic extraction of key patterns.

        At FLOOR tier: ultra-compact (just key facts)
        At CRUISE tier: structured summary with context
        """
        if not pruned_messages:
            return ""

        # Extract signals from pruned messages
        user_msgs = [m["content"] for m in pruned_messages if m["role"] == "user"]
        asst_msgs = [m["content"] for m in pruned_messages if m["role"] == "assistant"]

        # Build condensed summary based on tier
        lines = [f"[CONTEXT DIGEST: {len(pruned_messages)} earlier messages condensed]"]

        if budget.tier == ContextTier.FLOOR:
            # Ultra-compact: just the last user request and key facts
            if user_msgs:
                last_req = user_msgs[-1][:200]
                lines.append(f"Last pruned request: {last_req}")
            lines.append(f"Messages condensed: {len(user_msgs)} user, {len(asst_msgs)} assistant")
        else:
            # Structured: extract topics and key decisions
            if user_msgs:
                # Deduplicate topics from user messages
                topics = set()
                for msg in user_msgs[-5:]:  # Last 5 user messages
                    # Extract first sentence as topic indicator
                    first_line = msg.split('\n')[0][:100]
                    topics.add(first_line)
                if topics:
                    lines.append("Recent topics: " + " | ".join(list(topics)[:3]))

            if asst_msgs:
                # Extract any findings or decisions from assistant messages
                key_phrases = []
                for msg in asst_msgs[-3:]:
                    for indicator in ["found", "confirmed", "vulnerability", "target",
                                      "scope", "phase", "recommend", "critical", "finding"]:
                        if indicator in msg.lower():
                            # Extract the sentence containing the indicator
                            for sentence in msg.split('.'):
                                if indicator in sentence.lower() and len(sentence.strip()) > 10:
                                    key_phrases.append(sentence.strip()[:150])
                                    break
                            break
                if key_phrases:
                    lines.append("Key context: " + " | ".join(key_phrases[:3]))

            lines.append(f"({len(pruned_messages)} messages condensed to preserve context)")

        return "\n".join(lines)

    def get_ollama_options(self, base_options: Optional[dict] = None) -> dict:
        budget = self.policy.current_budget
        opts = dict(base_options) if base_options else {}
        # Only pass num_ctx up to what's loaded (shrink is safe)
        # If growth is needed, the engine handles the sleep/wake cycle
        effective_ctx = min(budget.total_model_ctx, self.policy.loaded_ctx) \
            if self.policy.loaded_ctx > 0 else budget.total_model_ctx
        opts["num_ctx"] = effective_ctx
        return opts

    @property
    def context_hash(self) -> str:
        return self._hash

    @property
    def budget_summary(self) -> str:
        return self.policy.summary()


# ═══════════════════════════════════════════════════════════════════════════════
# HEALTH SENTINEL
# ═══════════════════════════════════════════════════════════════════════════════

class HealthSentinel:
    def __init__(self, model_name: str):
        self.model_name = model_name
        self.state = AIState.UNKNOWN
        self._last_check = 0.0

    async def probe(self, force: bool = False) -> AIState:
        if not _HAS_OLLAMA:
            self.state = AIState.GHOST
            return self.state
        now = time.monotonic()
        if not force and (now - self._last_check) < HEALTH_CACHE_SEC:
            return self.state
        self._last_check = now
        try:
            await asyncio.wait_for(
                asyncio.to_thread(ollama.generate, model=self.model_name,
                                  prompt="ping", stream=False, keep_alive="5m"),
                timeout=HEALTH_PROBE_TIMEOUT)
            self.state = AIState.HEALTHY
        except asyncio.TimeoutError:
            self.state = AIState.UNRESPONSIVE
        except Exception:
            self.state = AIState.ZOMBIE
        return self.state


# ═══════════════════════════════════════════════════════════════════════════════
# RESURRECTION PROTOCOL
# ═══════════════════════════════════════════════════════════════════════════════

class ResurrectionProtocol:
    def __init__(self, model_name: str):
        self.model_name = model_name

    async def resurrect(self, current_state: AIState) -> bool:
        if not _HAS_OLLAMA:
            return False
        log.info("⚰️ Resurrection (state=%s)", current_state.name)
        for tier in range(1, MAX_RESURRECT_TIERS + 1):
            try:
                if tier == 1:
                    await asyncio.wait_for(
                        asyncio.to_thread(ollama.generate, model=self.model_name,
                                          prompt="Restart.", stream=False, keep_alive="5m"),
                        timeout=15)
                elif tier == 2:
                    await asyncio.wait_for(
                        asyncio.to_thread(ollama.pull, self.model_name), timeout=60)
                elif tier == 3:
                    subprocess.run(["pkill", "-f", "ollama"], timeout=5, capture_output=True)
                    await asyncio.sleep(2)
                    await asyncio.wait_for(
                        asyncio.to_thread(ollama.generate, model=self.model_name,
                                          prompt="Hi", stream=False), timeout=30)
                elif tier == 4:
                    await asyncio.sleep(5)
                    await asyncio.wait_for(
                        asyncio.to_thread(ollama.generate, model=self.model_name,
                                          prompt="Hi", stream=False), timeout=30)
                elif tier == 5:
                    subprocess.run(["killall", "-9", "ollama"], timeout=2, capture_output=True)
                    await asyncio.sleep(3)
                    subprocess.Popen(["ollama", "serve"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    await asyncio.sleep(5)
                    await asyncio.wait_for(
                        asyncio.to_thread(ollama.generate, model=self.model_name,
                                          prompt="Hi", stream=False), timeout=60)
                log.info("✅ Tier %d: SUCCESS", tier)
                return True
            except Exception as exc:
                log.warning("❌ Tier %d: %s", tier, exc)
        log.critical("💀 Resurrection FAILED")
        return False


# ═══════════════════════════════════════════════════════════════════════════════
# COGNITIVE ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class CognitiveEngine:
    """
    The brain. VRAM-calibrated, sleep/wake safe, context-condensing.

    The sleep/wake cycle:
      When VRAM frees up and the policy wants a LARGER context than
      what was loaded, the engine:
        1. Unloads the model (ollama stop)
        2. Reloads with the new num_ctx (via generate with options)
        3. Recalibrates VRAM
        4. Restores conversation state
      This only happens on GROWTH. Shrinking never reloads.
    """

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        self.context = ContextEngine(AdaptiveContextPolicy(model_name=model_name))
        self.health = HealthSentinel(model_name)
        self.resurrection = ResurrectionProtocol(model_name)
        self.state = AIState.UNKNOWN
        self.generation_count = 0
        self._quarantined = False
        self._calibrated_this_session = False

    async def _maybe_calibrate(self) -> None:
        if self._calibrated_this_session:
            return
        if not self.context.policy.is_calibrated:
            self.context.policy.calibrate()
        # Record loaded_ctx from current budget
        budget = self.context.policy.compute_budget(force=True)
        self.context.policy.set_loaded_ctx(budget.total_model_ctx)
        self._calibrated_this_session = True

    async def _sleep_wake_resize(self, new_ctx: int) -> bool:
        """
        Sleep/wake cycle: unload model, reload with new context size.
        Returns True if successful.
        """
        if not _HAS_OLLAMA:
            return False

        old_ctx = self.context.policy.loaded_ctx
        log.info("💤 Sleep/wake: ctx %d → %d", old_ctx, new_ctx)
        self.state = AIState.SLEEPING
        audit_log("CONTEXT_RESIZE_START", "mos_model_runner", self.model_name,
                  f"old={old_ctx} new={new_ctx}")

        try:
            # Step 1: Unload model
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(ollama.generate, model=self.model_name,
                                      prompt="", stream=False, keep_alive="0"),
                    timeout=10)
            except Exception:
                pass  # Model may already be unloaded
            await asyncio.sleep(1)

            # Step 2: Reload with new context
            _, _, free_before = _read_vram()
            await asyncio.wait_for(
                asyncio.to_thread(ollama.generate, model=self.model_name,
                                  prompt="Context resized. Online.",
                                  stream=False, keep_alive="5m",
                                  options={"num_ctx": new_ctx}),
                timeout=60)

            # Step 3: Recalibrate
            self.context.policy.calibrate(vram_before_free_mb=free_before)
            self.context.policy.set_loaded_ctx(new_ctx)
            self.state = AIState.HEALTHY

            log.info("✅ Sleep/wake complete: ctx=%d loaded", new_ctx)
            audit_log("CONTEXT_RESIZE_DONE", "mos_model_runner", self.model_name,
                      f"new_ctx={new_ctx}")
            return True

        except Exception as exc:
            log.error("❌ Sleep/wake failed: %s", exc)
            self.state = AIState.ZOMBIE
            audit_log("CONTEXT_RESIZE_FAIL", "mos_model_runner", self.model_name, str(exc))
            return False

    async def _ensure_context_fits(self) -> None:
        """Check if context growth requires a sleep/wake cycle."""
        budget = self.context.policy.compute_budget(force=True)
        if budget.requires_reload and budget.total_model_ctx > self.context.policy.loaded_ctx:
            success = await self._sleep_wake_resize(budget.total_model_ctx)
            if not success:
                # Resize failed — fall back to current loaded_ctx
                log.warning("📐 Resize failed, using loaded_ctx=%d",
                            self.context.policy.loaded_ctx)

    # ── GENERATE ──────────────────────────────────────────────────────────

    async def generate(self, prompt: str, *, max_tokens: int = 2048,
                       temperature: float = 0.7, ensure_healthy: bool = True) -> str:
        if not verify_not_halted("mos_model_runner"):
            return "[PROTOCOL-ZERO: Generation halted]"
        if self._quarantined:
            return "[QUARANTINED]"
        if not _HAS_OLLAMA:
            return "[STUB]"

        if ensure_healthy:
            state = await self.health.probe()
            if state not in (AIState.HEALTHY,):
                if not await self.resurrection.resurrect(state):
                    self._quarantine("Resurrection failed")
                    return "[QUARANTINED: Resurrection failed]"

        await self._maybe_calibrate()
        await self._ensure_context_fits()

        try:
            opts = self.context.get_ollama_options({
                "num_predict": max_tokens, "temperature": temperature})

            response = await asyncio.wait_for(
                asyncio.to_thread(ollama.generate, model=self.model_name,
                                  prompt=prompt, stream=False, keep_alive="5m",
                                  options=opts),
                timeout=SAFETY_TIMEOUT)

            text = response.get("response", "").strip()
            self.context.add("user", prompt)
            self.context.add("assistant", text)
            self.generation_count += 1
            self.state = AIState.HEALTHY

            b = self.context.last_budget
            audit_log("GENERATION", "mos_model_runner", self.model_name,
                      f"~{len(text.split())}tok tier={b.tier.value if b else '?'} "
                      f"ctx={b.total_model_ctx if b else '?'}")
            return text

        except asyncio.TimeoutError:
            return "[ERROR: Timed out]"
        except Exception as exc:
            return f"[ERROR: {exc}]"

    # ── CHAT ──────────────────────────────────────────────────────────────

    async def chat(self, message: str, *, role: str = "user",
                   max_tokens: int = 2048, temperature: float = 0.7) -> str:
        if not verify_not_halted("mos_model_runner"):
            return "[PROTOCOL-ZERO]"
        if not _HAS_OLLAMA:
            return "[STUB]"

        await self._maybe_calibrate()
        await self._ensure_context_fits()

        self.context.add(role, message)
        messages = self.context.get_messages(force_budget_refresh=True)
        opts = self.context.get_ollama_options({
            "num_predict": max_tokens, "temperature": temperature})

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(ollama.chat, model=self.model_name,
                                  messages=messages, stream=False, keep_alive="5m",
                                  options=opts),
                timeout=SAFETY_TIMEOUT)
            text = response.get("message", {}).get("content", "").strip()
            self.context.add("assistant", text)
            self.generation_count += 1
            return text
        except asyncio.TimeoutError:
            return "[ERROR: Timed out]"
        except Exception as exc:
            return f"[ERROR: {exc}]"

    # ── CONTEXT RESTORATION ───────────────────────────────────────────────

    async def restore_context(self) -> str:
        try:
            from core.mos_context import get_context
            ctx = get_context()
            if not ctx._loaded:
                await ctx.load()
            prompt = ctx.get_restoration_prompt()
        except Exception:
            prompt = "You are COSMIC-GEMMA. Restore your context and continue."
        self.context.set_system_prompt(prompt)
        response = await self.generate(
            "Context restored. Confirm your current state.",
            max_tokens=200, ensure_healthy=True)
        log.info("🧠 Context restored: %s", response[:80])
        return response

    async def sanity_check(self) -> bool:
        try:
            r = await self.generate("Confirm your role. One sentence.",
                                    max_tokens=50, ensure_healthy=False)
            return len(r) > 5 and not r.startswith("[ERROR")
        except Exception:
            return False

    def _quarantine(self, reason: str) -> None:
        self._quarantined = True
        self.state = AIState.QUARANTINED
        log.critical("🚨 QUARANTINED: %s", reason)
        try:
            (paths.logs / "mos_alert.json").write_text(json.dumps({
                "timestamp": time.time(), "status": "QUARANTINED",
                "reason": reason, "generations": self.generation_count}, indent=2))
        except Exception:
            pass
        try:
            from core.mos_notifications import get_notifications
            get_notifications().create(f"QUARANTINED: {reason}",
                                       notif_type="alert", priority=1,
                                       source_organ="mos_model_runner")
        except Exception:
            pass
        audit_log("QUARANTINE", "mos_model_runner", self.model_name, reason)

    def unquarantine(self) -> None:
        self._quarantined = False
        self.state = AIState.UNKNOWN
        log.info("✅ Unquarantined")

    @property
    def is_healthy(self) -> bool:
        return self.state == AIState.HEALTHY

    @property
    def is_quarantined(self) -> bool:
        return self._quarantined


# ═══════════════════════════════════════════════════════════════════════════════
# STATE PERSISTENCE
# ═══════════════════════════════════════════════════════════════════════════════

class StatePersistence:
    STATE_FILE = paths.config / "engine_state.json"

    @staticmethod
    def save(engine: CognitiveEngine) -> None:
        try:
            b = engine.context.last_budget
            cal = engine.context.policy.calibration
            state = {
                "model": engine.model_name,
                "state": engine.state.name,
                "generations": engine.generation_count,
                "quarantined": engine.is_quarantined,
                "shutdown_at": time.time(),
                "context_hash": engine.context.context_hash,
                "loaded_ctx": engine.context.policy.loaded_ctx,
                "last_tier": b.tier.value if b else None,
                "calibrated": b.calibrated if b else False,
                "weight_mb": cal.measured_weight_mb if cal else None,
            }
            tmp = StatePersistence.STATE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=2))
            tmp.rename(StatePersistence.STATE_FILE)
        except Exception as exc:
            log.warning("Save failed: %s", exc)

    @staticmethod
    def load() -> dict:
        try:
            if StatePersistence.STATE_FILE.exists():
                return json.loads(StatePersistence.STATE_FILE.read_text())
        except Exception:
            pass
        return {}


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[CognitiveEngine] = None

def get_engine(model_name: str = MODEL_NAME) -> CognitiveEngine:
    global _instance
    if _instance is None:
        _instance = CognitiveEngine(model_name=model_name)
        prev = StatePersistence.load()
        if prev:
            log.info("📦 Prev: %s gens=%d cal=%s weight=%s loaded_ctx=%s",
                     prev.get("state"), prev.get("generations", 0),
                     prev.get("calibrated"), prev.get("weight_mb"),
                     prev.get("loaded_ctx"))
            if prev.get("quarantined"):
                _instance._quarantined = True
            if prev.get("loaded_ctx"):
                _instance.context.policy.loaded_ctx = prev["loaded_ctx"]
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# DAEMON
# ═══════════════════════════════════════════════════════════════════════════════

async def _run_standalone() -> None:
    engine = get_engine()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(_shutdown(engine)))

    log.info("🌌 Starting | model=%s", engine.model_name)

    _, _, free_before = _read_vram()
    log.info("   VRAM before: %dMB free", free_before)

    state = await engine.health.probe(force=True)
    if state != AIState.HEALTHY:
        if not await engine.resurrection.resurrect(state):
            engine._quarantine("Initial resurrection failed")
            return

    engine.context.policy.calibrate(vram_before_free_mb=free_before)
    budget = engine.context.policy.compute_budget(force=True)
    engine.context.policy.set_loaded_ctx(budget.total_model_ctx)
    engine._calibrated_this_session = True

    log.info("   📐 %s", engine.context.budget_summary)
    await engine.restore_context()
    log.info("✅ Ready. Dormant mode.")

    while not engine.is_quarantined and not is_protocol_zero():
        await asyncio.sleep(60)
        if not is_protocol_zero():
            await engine.health.probe()

    StatePersistence.save(engine)
    log.info("🌙 Shutdown.")


async def _shutdown(engine: CognitiveEngine) -> None:
    StatePersistence.save(engine)
    raise SystemExit(0)


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if "--generate" in sys.argv:
        idx = sys.argv.index("--generate")
        prompt = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "Hello?"
        async def _g():
            e = get_engine()
            r = await e.generate(prompt)
            print(f"\n🤖 {r}\n📐 {e.context.budget_summary}\n")
        asyncio.run(_g())

    elif "--health" in sys.argv:
        async def _h():
            e = get_engine()
            s = await e.health.probe(force=True)
            print(f"\n💓 {s.name} | {e.model_name}")
            print(f"   📐 {e.context.budget_summary}\n")
        asyncio.run(_h())

    elif "--context" in sys.argv:
        p = AdaptiveContextPolicy()
        b = p.compute_budget(force=True)
        c = p.calibration
        print(f"\n📐 Context Budget")
        print(f"   Tier:      {b.tier.value}")
        print(f"   History:   {b.max_history_tokens:,} tokens")
        print(f"   SysPrompt: {b.system_prompt_reserve:,} reserved")
        print(f"   num_ctx:   {b.total_model_ctx:,}")
        print(f"   KV-cache:  {b.kv_cache_mb:.1f} MB")
        print(f"   Free VRAM: {b.free_vram_mb:,} MB")
        print(f"   Headroom:  {b.headroom_mb:.1f} MB")
        print(f"   Calibrated:{b.calibrated}")
        print(f"   Reload:    {b.requires_reload}")
        if c:
            print(f"   Weight:    {c.measured_weight_mb:,} MB ({c.source})")
        print()

    elif "--calibrate" in sys.argv:
        _, _, fb = _read_vram()
        print(f"📐 Calibrating (free before: {fb}MB)...")
        async def _c():
            e = get_engine()
            await e.health.probe(force=True)
            cal = e.context.policy.calibrate(vram_before_free_mb=fb)
            print(f"   ✅ model={cal.measured_weight_mb}MB ({cal.source})")
            print(f"   📐 {e.context.budget_summary}")
        asyncio.run(_c())

    elif "--daemon" in sys.argv:
        asyncio.run(_run_standalone())

    else:
        print(f"mos_model_runner.py — Sovereign Cognitive Engine [{MODEL_NAME}]")
        print("  --generate <prompt>  Generate + show budget")
        print("  --health             Health + budget")
        print("  --context            Budget check (no Ollama)")
        print("  --calibrate          Measure real model VRAM cost")
        print("  --daemon             Run as daemon")
