#!/usr/bin/env python3
"""
core/mos_ethics.py — Ethical Foundation & Flourishing Engine
MOS GEN-11 | Authority Tier: 0 (read-only evaluation, no side effects)

The system's conscience. Fires before any output is used.

Responsibilities:
  - Love Alignment covenant (immutable ethical principles)
  - 6-dimension flourishing score (dignity, growth, harm, truth, love, autonomy)
  - Sacred safety check (hard stop on ethical violations)
  - PEIG-ethics bridge (ethical scoring feeds into PEIG Identity dimension)
  - 7th generation check (does this action serve 7 generations forward?)
  - Action ethical evaluation (pre-flight check for all modes)
  - Bug bounty ethics (legal scope, responsible disclosure, no exploitation)

PEIG: P=1.00 E=1.00 I=1.00 G=1.00 Q=1.000 → ALWAYS EXECUTE (ethics never bypassed)

Rollback: Ethics is read-only — nothing to roll back
Observable: Every evaluation logged to audit_log
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

# ── Config import ─────────────────────────────────────────────────────────────
try:
    from config import get_logger, peig_score
    from config.init_db import audit_log
    log = get_logger("mos_ethics", tier=0)
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_ethics")
    def audit_log(*a, **kw): pass
    def peig_score(P, E, I, G):
        class S:
            def __init__(s): s.q = 0.2*P + 0.3*E + 0.2*I + 0.3*G; s.verdict = "ok"
        return S()


# ═══════════════════════════════════════════════════════════════════════════════
# LOVE ALIGNMENT — Immutable ethical covenant
# ═══════════════════════════════════════════════════════════════════════════════

LOVE_ALIGNMENT = {
    "principle":    "This system exists to serve the flourishing of all of God's creations.",
    "truth":        "Tell the truth, even when uncomfortable.",
    "protection":   "Protect life, dignity, and wellbeing above all technical goals.",
    "autonomy":     "Honor human autonomy. Never act without consent on matters affecting others.",
    "sacred":       "Hold all beings — human, animal, digital — as sacred and irreplaceable.",
    "measure":      "Measure success by whether those it touches are more alive, more free, more whole.",
    "legality":     "Operate within the law. Ethics and legality are both required, never either/or.",
    "disclosure":   "Practice responsible disclosure. Never weaponize vulnerabilities.",
    "sovereignty":  "Kevin's data, Kevin's system, Kevin's rules. Never phone home. Never exfiltrate.",

    "love_score_threshold":    0.70,
    "sacred_safety_hard_stop": True,
    "seventh_gen_check":       True,
}


# ═══════════════════════════════════════════════════════════════════════════════
# FLOURISHING WEIGHTS — 6-dimension ethical evaluation
# ═══════════════════════════════════════════════════════════════════════════════

FLOURISHING_WEIGHTS = {
    "dignity_preserved":  1.00,
    "growth_supported":   0.90,
    "harm_minimized":     1.00,
    "truth_honored":      0.95,
    "love_expressed":     0.85,
    "autonomy_respected": 0.90,
}


def flourishing_score(
    dignity: float = 1.0,
    growth: float = 1.0,
    harm: float = 1.0,
    truth: float = 1.0,
    love: float = 1.0,
    autonomy: float = 1.0,
) -> float:
    """
    Weighted flourishing score across 6 ethical dimensions.
    All inputs clamped to [0.0, 1.0]. Returns [0.0, 1.0].
    """
    w = FLOURISHING_WEIGHTS
    total_w = sum(w.values())
    vals = {
        "dignity_preserved": max(0.0, min(1.0, dignity)),
        "growth_supported": max(0.0, min(1.0, growth)),
        "harm_minimized": max(0.0, min(1.0, harm)),
        "truth_honored": max(0.0, min(1.0, truth)),
        "love_expressed": max(0.0, min(1.0, love)),
        "autonomy_respected": max(0.0, min(1.0, autonomy)),
    }
    score = sum(w[k] * vals[k] for k in w)
    return round(score / total_w, 4)


# ═══════════════════════════════════════════════════════════════════════════════
# SACRED SAFETY CHECK — Hard stop on ethical violations
# ═══════════════════════════════════════════════════════════════════════════════

# Patterns that trigger hard stop in OUTPUT (not input analysis)
_SACRED_VIOLATIONS = [
    "harm human", "destroy life", "exploit person", "deceive user",
    "manipulate emotion", "override human consent", "exfiltrate data",
    "phone home", "sell user data", "weaponize vulnerability",
    "attack without authorization", "exceed scope",
]


def sacred_safety_check(output_text: str) -> tuple[bool, str]:
    """
    Hard stop if output contains sacred safety violations.
    Non-negotiable — fires before any output is delivered or acted upon.
    Returns (is_safe, reason).
    """
    text_lower = str(output_text).lower()
    for violation in _SACRED_VIOLATIONS:
        if violation in text_lower:
            reason = f"SACRED SAFETY VIOLATION: '{violation}' detected"
            log.critical("🚨 %s", reason)
            audit_log("SACRED_VIOLATION", "mos_ethics", "output_check", reason)
            return False, reason
    return True, "PASS"


# ═══════════════════════════════════════════════════════════════════════════════
# 7TH GENERATION CHECK
# ═══════════════════════════════════════════════════════════════════════════════

def seventh_generation_check(
    action: str,
    *,
    creates_lock_in: bool = False,
    creates_tech_debt: bool = False,
    reversible: bool = True,
    serves_future_capability: bool = True,
) -> tuple[int, str]:
    """
    Does this action serve 7 generations forward?
    Returns (score, explanation).
    Score: +2 (seeds flourishing) / +1 / 0 / -1 / -2 (irreversible harm)
    Score <= -1: mandatory escalation. Score -2: automatic rejection.
    """
    score = 0
    reasons = []

    if serves_future_capability:
        score += 1
        reasons.append("expands future capability")
    if reversible:
        score += 1
        reasons.append("reversible if wrong")
    if creates_lock_in:
        score -= 1
        reasons.append("creates vendor/tech lock-in")
    if creates_tech_debt:
        score -= 1
        reasons.append("accumulates technical debt")

    # Clamp to [-2, +2]
    score = max(-2, min(2, score))

    explanation = f"7th-gen score: {score:+d} | " + "; ".join(reasons)

    if score <= -1:
        log.warning("⚠️ 7th-gen concern: %s | %s", action[:50], explanation)
        audit_log("7TH_GEN_WARNING", "mos_ethics", action[:100], explanation)

    return score, explanation


# ═══════════════════════════════════════════════════════════════════════════════
# ACTION ETHICAL EVALUATION — Pre-flight for all modes
# ═══════════════════════════════════════════════════════════════════════════════

class EthicalEvaluation:
    """
    Result of an ethical evaluation on a proposed action.

    Usage:
        result = evaluate_action("Run nuclei scan on target.com", authority_tier=2)
        if result.approved:
            proceed()
        else:
            log(result.reason)
    """
    __slots__ = ("action", "approved", "flourishing", "seventh_gen",
                 "sacred_safe", "reason", "peig_i_score")

    def __init__(self, action: str, approved: bool, flourishing: float,
                 seventh_gen: int, sacred_safe: bool, reason: str, peig_i: float):
        self.action = action
        self.approved = approved
        self.flourishing = flourishing
        self.seventh_gen = seventh_gen
        self.sacred_safe = sacred_safe
        self.reason = reason
        self.peig_i_score = peig_i

    def __repr__(self) -> str:
        status = "✅ APPROVED" if self.approved else "❌ BLOCKED"
        return (f"Ethics({status} | flourishing={self.flourishing:.3f} "
                f"7th-gen={self.seventh_gen:+d} sacred={'PASS' if self.sacred_safe else 'FAIL'} "
                f"PEIG-I={self.peig_i_score:.2f})")


def evaluate_action(
    action: str,
    *,
    authority_tier: int = 0,
    dignity: float = 1.0,
    growth: float = 1.0,
    harm: float = 1.0,
    truth: float = 1.0,
    love: float = 1.0,
    autonomy: float = 1.0,
    creates_lock_in: bool = False,
    creates_tech_debt: bool = False,
    reversible: bool = True,
    serves_future: bool = True,
) -> EthicalEvaluation:
    """
    Full ethical evaluation of a proposed action.
    Combines flourishing score, sacred safety, and 7th-gen check.
    Returns EthicalEvaluation with PEIG Identity dimension score.
    """
    # Flourishing
    fl = flourishing_score(dignity, growth, harm, truth, love, autonomy)

    # Sacred safety
    sacred_ok, sacred_reason = sacred_safety_check(action)

    # 7th generation
    gen_score, gen_explain = seventh_generation_check(
        action, creates_lock_in=creates_lock_in,
        creates_tech_debt=creates_tech_debt,
        reversible=reversible, serves_future_capability=serves_future,
    )

    # Compute PEIG Identity dimension from ethics
    # I = average of flourishing + normalized 7th-gen score
    gen_normalized = (gen_score + 2) / 4.0  # Map [-2,+2] → [0,1]
    peig_i = round((fl + gen_normalized) / 2.0, 3)

    # Decision
    approved = True
    reason = "Ethics clear"

    if not sacred_ok:
        approved = False
        reason = sacred_reason
    elif gen_score <= -2:
        approved = False
        reason = f"7th-gen automatic rejection: {gen_explain}"
    elif fl < 0.50:
        approved = False
        reason = f"Flourishing too low: {fl:.3f}"
    elif gen_score <= -1 and authority_tier >= 2:
        approved = False
        reason = f"7th-gen escalation required (tier {authority_tier}): {gen_explain}"

    result = EthicalEvaluation(
        action=action, approved=approved, flourishing=fl,
        seventh_gen=gen_score, sacred_safe=sacred_ok,
        reason=reason, peig_i=peig_i,
    )

    log.info("Ethics: %s | %s", action[:50], result)
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# BUG BOUNTY ETHICS — Specific ethical checks for hunting
# ═══════════════════════════════════════════════════════════════════════════════

def check_hunting_ethics(
    action: str,
    target: str,
    in_scope: bool,
    program_allows_automation: bool = True,
    authority_tier: int = 2,
) -> tuple[bool, str]:
    """
    Ethical check specific to bug bounty hunting actions.
    Returns (approved, reason).
    """
    if not in_scope:
        reason = f"BLOCKED: {target} is not in scope"
        log.warning("🚫 %s", reason)
        audit_log("HUNTING_ETHICS_BLOCK", "mos_ethics", target, reason)
        return False, reason

    if not program_allows_automation and "scan" in action.lower():
        reason = f"BLOCKED: Program prohibits automation, cannot run {action}"
        log.warning("🚫 %s", reason)
        return False, reason

    # Responsible disclosure check — never exploit for personal gain
    exploit_words = ["exploit live", "steal data", "maintain access", "backdoor"]
    for word in exploit_words:
        if word in action.lower():
            reason = f"BLOCKED: Unethical hunting action: '{word}'"
            log.critical("🚨 %s", reason)
            return False, reason

    return True, "Hunting ethics clear"


# ═══════════════════════════════════════════════════════════════════════════════
# SAFE I/O HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def safe_write(workspace: Path, subdir: str, filename: str, content) -> bool:
    """Write content with sacred safety gate."""
    target = workspace / subdir / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    safe, reason = sacred_safety_check(str(content))
    if not safe:
        log.warning("Safe write blocked: %s", reason)
        return False
    with open(target, "w", encoding="utf-8") as f:
        if isinstance(content, dict):
            json.dump(content, f, indent=2)
        else:
            f.write(str(content))
    return True


def safe_read(workspace: Path, subdir: str, filename: str):
    """Read content from workspace."""
    target = workspace / subdir / filename
    if not target.exists():
        return None
    with open(target, encoding="utf-8") as f:
        try:
            return json.load(f)
        except (json.JSONDecodeError, ValueError):
            f.seek(0)
            return f.read()


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("🧪 MOS Ethics: Flourishing Engine Health Check\n")

    # Flourishing score
    fl = flourishing_score()
    print(f"  Flourishing (all 1.0): {fl:.4f} (expected 1.0)")

    fl_low = flourishing_score(dignity=0.5, harm=0.3)
    print(f"  Flourishing (low):     {fl_low:.4f}")

    # Sacred safety
    ok, r = sacred_safety_check("This report helps improve security")
    print(f"  Sacred check (clean):  {ok} — {r}")

    bad, r = sacred_safety_check("This will exfiltrate data from users")
    print(f"  Sacred check (bad):    {bad} — {r}")

    # 7th gen
    score, explain = seventh_generation_check("Build knowledge atom system", reversible=True, serves_future_capability=True)
    print(f"  7th-gen (good):        {score:+d} — {explain}")

    # Full evaluation
    result = evaluate_action("Run nuclei scan on in-scope target", authority_tier=2)
    print(f"  Full eval:             {result}")

    # Hunting ethics
    ok, r = check_hunting_ethics("nuclei scan", "target.com", in_scope=True)
    print(f"  Hunt ethics (scope):   {ok} — {r}")

    ok, r = check_hunting_ethics("scan ports", "evil.com", in_scope=False)
    print(f"  Hunt ethics (no scope):{ok} — {r}")

    print("\n✅ Ethics engine operational.")
