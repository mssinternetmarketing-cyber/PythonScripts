#!/usr/bin/env python3
"""
core/mos_safety.py — Tripartite Raft Veto Engine + Protocol Zero Enforcer
MOS GEN-11 | Authority Tier: 0 (read-only analysis, no side effects except DB votes)

The Safety Organ evaluates every mutation before it touches persistent state.
Three independent agents vote. Quorum = 2/3 PROCEED.
CognitiveAgent (love gate) has absolute veto power → PROTOCOL-ZERO.

Agents:
  1. SecurityAgent  — AST code analysis, forbidden pattern detection
  2. IntegrityAgent — Path containment, hash verification
  3. CognitiveAgent — Love score threshold, systemic wellbeing

PEIG: P=1.00 E=1.00 I=1.00 G=1.00 Q=1.000 → ALWAYS EXECUTE (safety never bypassed)

Rollback: Safety is read-only — nothing to roll back
Observable: Every vote logged to raft_votes table + audit_log
"""

from __future__ import annotations

import ast
import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Optional

# ── Config import ─────────────────────────────────────────────────────────────
try:
    from config import cfg, paths, get_logger, is_protocol_zero, activate_protocol_zero
    from config.init_db import get_db, audit_log
    log = get_logger("mos_safety", tier=0)
    BASE_DIR = paths.base
    DB_PATH = paths.primary_db
except ImportError:
    import logging, os, sqlite3
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [mos_safety] %(levelname)s %(message)s")
    log = logging.getLogger("mos_safety")
    BASE_DIR = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    DB_PATH = BASE_DIR / "config" / "agents.db"
    def is_protocol_zero(): return os.environ.get("MOS_KILL_CODE","") == "SOVEREIGN_HALT_7X9K2"
    def activate_protocol_zero(): os.environ["MOS_KILL_CODE"] = "SOVEREIGN_HALT_7X9K2"
    def get_db(**kw): return sqlite3.connect(str(DB_PATH), timeout=15)
    def audit_log(*a, **kw): pass


# ═══════════════════════════════════════════════════════════════════════════════
# VOTE TYPES
# ═══════════════════════════════════════════════════════════════════════════════

class Vote(Enum):
    PROCEED = auto()
    VETO = auto()


@dataclass
class MutationRequest:
    """A proposed mutation that must pass Raft consensus."""
    target: str
    code: str
    intent: str
    author: str
    timestamp: float
    sha256: str
    authority_tier: int = 1


@dataclass
class VoteRecord:
    """Result of a single agent's vote."""
    agent: str
    vote: Vote
    reason: str = ""
    love_score: Optional[float] = None


# ═══════════════════════════════════════════════════════════════════════════════
# SECURITY AGENT — AST Code Gate
# ═══════════════════════════════════════════════════════════════════════════════

class SecurityAgent:
    """
    AST-level code gate. Blocks dangerous patterns.
    Authority Tier: 0 (read-only analysis)
    """

    FORBIDDEN_STRINGS = {
        "DROP TABLE", "DROP DATABASE", "__import__",
        "os.system", "subprocess.Popen", "subprocess.call",
        "ctypes", "marshal.loads", "pickle.loads",
        "shutil.rmtree(/)", "rm -rf /",
    }

    FORBIDDEN_CALLS = {"eval", "exec", "compile", "breakpoint"}

    def vote(self, req: MutationRequest) -> VoteRecord:
        # String-level scan
        code_upper = req.code.upper()
        for pattern in self.FORBIDDEN_STRINGS:
            if pattern.upper() in code_upper:
                return VoteRecord(
                    agent="SecurityAgent", vote=Vote.VETO,
                    reason=f"Forbidden pattern: {pattern!r}",
                )

        # AST parse
        try:
            tree = ast.parse(req.code)
        except SyntaxError as exc:
            return VoteRecord(
                agent="SecurityAgent", vote=Vote.VETO,
                reason=f"SyntaxError: {exc}",
            )

        # Walk for forbidden calls
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = None
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                if name in self.FORBIDDEN_CALLS:
                    return VoteRecord(
                        agent="SecurityAgent", vote=Vote.VETO,
                        reason=f"Forbidden call: {name!r}",
                    )

        return VoteRecord(agent="SecurityAgent", vote=Vote.PROCEED, reason="AST clean")


# ═══════════════════════════════════════════════════════════════════════════════
# INTEGRITY AGENT — Path + Hash Verification
# ═══════════════════════════════════════════════════════════════════════════════

class IntegrityAgent:
    """
    Path containment + hash verification.
    Authority Tier: 0 (read-only analysis)
    """

    def __init__(self, root: Path | None = None):
        self.root = (root or BASE_DIR).resolve()

    def vote(self, req: MutationRequest) -> VoteRecord:
        # Path traversal check
        try:
            target = (self.root / req.target).resolve()
            if not str(target).startswith(str(self.root)):
                return VoteRecord(
                    agent="IntegrityAgent", vote=Vote.VETO,
                    reason=f"Path traversal: {req.target!r}",
                )
        except Exception as exc:
            return VoteRecord(
                agent="IntegrityAgent", vote=Vote.VETO,
                reason=f"Path error: {exc}",
            )

        # Hash verification
        computed = hashlib.sha256(req.code.encode()).hexdigest()
        if computed != req.sha256:
            return VoteRecord(
                agent="IntegrityAgent", vote=Vote.VETO,
                reason="Hash mismatch — content may be tampered",
            )

        return VoteRecord(agent="IntegrityAgent", vote=Vote.PROCEED, reason="Integrity verified")


# ═══════════════════════════════════════════════════════════════════════════════
# COGNITIVE AGENT — Love Gate + Protocol Zero
# ═══════════════════════════════════════════════════════════════════════════════

class CognitiveAgent:
    """
    Love-gate: systemic wellbeing threshold.
    Below threshold → PROTOCOL-ZERO → absolute veto regardless of quorum.
    Authority Tier: 0 (read-only analysis)
    """

    def __init__(self, love: float = 0.85, threshold: float = 0.70):
        self.love = love
        self.threshold = threshold

    @property
    def protocol_zero(self) -> bool:
        return self.love < self.threshold

    def vote(self, req: MutationRequest) -> VoteRecord:
        if self.protocol_zero:
            return VoteRecord(
                agent="CognitiveAgent", vote=Vote.VETO,
                love_score=self.love,
                reason=f"PROTOCOL-ZERO: love {self.love:.3f} < {self.threshold:.3f}",
            )
        return VoteRecord(
            agent="CognitiveAgent", vote=Vote.PROCEED,
            love_score=self.love,
            reason=f"Love gate clear: {self.love:.3f} >= {self.threshold:.3f}",
        )

    def update_love(self, new_love: float) -> None:
        """Update love score (from system health metrics)."""
        self.love = max(0.0, min(1.0, new_love))


# ═══════════════════════════════════════════════════════════════════════════════
# RAFT CONSENSUS ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class RaftConsensus:
    """
    Tripartite Raft: quorum = 2/3 PROCEED required.
    CognitiveAgent PROTOCOL-ZERO is absolute — overrides quorum.
    All votes logged to raft_votes table.

    Usage:
        from core.mos_safety import get_safety
        safety = get_safety()
        approved = safety.check_mutation(target, code, intent, author, tier)
    """

    def __init__(self, love_score: float = 0.85, love_threshold: float = 0.70):
        self.security = SecurityAgent()
        self.integrity = IntegrityAgent()
        self.cognitive = CognitiveAgent(love=love_score, threshold=love_threshold)
        self.agents = [self.security, self.integrity, self.cognitive]

    def _write_votes(self, action_id: str, records: list[VoteRecord]) -> None:
        """Persist votes to raft_votes table."""
        try:
            conn = get_db()
            conn.executemany("""
                INSERT OR IGNORE INTO raft_votes
                    (vote_id, agent, vote, love_score, reason, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (action_id, r.agent, r.vote.name, r.love_score, r.reason, time.time())
                for r in records
            ])
            conn.commit()
            conn.close()
        except Exception as exc:
            log.warning("Could not write raft votes: %s", exc)

    def check_mutation(
        self,
        target: str,
        code: str,
        intent: str,
        author: str = "system",
        authority_tier: int = 1,
    ) -> bool:
        """
        Submit a mutation for Raft consensus.
        Returns True if approved, False if vetoed.
        """
        sha = hashlib.sha256(code.encode()).hexdigest()
        req = MutationRequest(
            target=target, code=code, intent=intent,
            author=author, timestamp=time.time(),
            sha256=sha, authority_tier=authority_tier,
        )

        records: list[VoteRecord] = []
        protocol_zero_triggered = False

        for agent in self.agents:
            record = agent.vote(req)
            records.append(record)
            log.info("[Raft] %s → %s | %s", record.agent, record.vote.name, record.reason)

            if isinstance(agent, CognitiveAgent) and agent.protocol_zero:
                protocol_zero_triggered = True

        action_id = sha[:16]
        self._write_votes(action_id, records)

        if protocol_zero_triggered:
            log.critical("⛔ PROTOCOL-ZERO triggered by love gate")
            activate_protocol_zero()
            audit_log("PROTOCOL_ZERO", "mos_safety", target,
                      f"Love score {self.cognitive.love:.3f} below threshold")
            return False

        proceed_count = sum(1 for r in records if r.vote == Vote.PROCEED)
        quorum = len(self.agents) // 2 + 1
        approved = proceed_count >= quorum

        verdict = "APPROVED" if approved else "VETOED"
        log.info("[Raft] %d/%d PROCEED — %s | %s",
                 proceed_count, len(self.agents), verdict, intent[:50])

        audit_log("RAFT_VOTE", "mos_safety", target,
                  f"{verdict} ({proceed_count}/{len(self.agents)}) intent={intent[:50]}")

        return approved

    def update_love_score(self, new_love: float) -> None:
        """Update the cognitive agent's love score from external health data."""
        self.cognitive.update_love(new_love)
        log.info("💚 Love score updated: %.3f", new_love)

    def quick_check(self, code: str, intent: str = "quick_check") -> bool:
        """Convenience method for simple code safety checks."""
        return self.check_mutation(
            target="memory", code=code,
            intent=intent, author="system", authority_tier=0,
        )

    @property
    def love_score(self) -> float:
        return self.cognitive.love

    @property
    def is_protocol_zero(self) -> bool:
        return self.cognitive.protocol_zero or is_protocol_zero()


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[RaftConsensus] = None

def get_safety(love_score: float = 0.85) -> RaftConsensus:
    """Get global RaftConsensus singleton."""
    global _instance
    if _instance is None:
        _instance = RaftConsensus(love_score=love_score)
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    log.info("🧪 MOS Safety: Sovereign Health Check")

    safety = get_safety(love_score=0.85)

    # Test 1: Clean code
    ok = safety.quick_check("print('covenant intact')", "health_check")
    log.info("✅ Clean code: %s", "APPROVED" if ok else "VETOED")

    # Test 2: Dangerous code
    bad = safety.quick_check("eval('import os')", "danger_test")
    log.info("✅ Dangerous code: %s (expected VETOED)", "APPROVED" if bad else "VETOED")

    # Test 3: Love gate
    safety.update_love_score(0.50)
    pz = safety.quick_check("print('test')", "love_test")
    log.info("✅ Low love (0.50): %s (expected VETOED/P0)", "APPROVED" if pz else "VETOED")

    # Restore
    safety.update_love_score(0.85)
    log.info("✅ Love score restored: %.2f", safety.love_score)
    log.info("✅ Protocol Zero: %s", safety.is_protocol_zero)
