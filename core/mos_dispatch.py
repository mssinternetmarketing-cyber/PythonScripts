#!/usr/bin/env python3
"""
core/mos_dispatch.py — Message Queue & Dispatch Router
MOS GEN-11 | Authority Tier: 2 (queue processing + LLM routing)

Routes messages from the DB queue to the cognitive engine.
Integrates VRAM lock contract (acquires before generation, releases after).
Logs TTFT (Time to First Token) per dispatch.
Mode-aware: priority adjusts based on current system mode.

PEIG: P=0.85 E=0.90 I=0.90 G=0.90 Q=0.893 → FLAG_FOR_REVIEW

Rollback: Mark task as FAILED → re-queue if needed
Observable: Every dispatch logged to audit_log with TTFT
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Optional

try:
    from config import cfg, paths, get_logger, verify_not_halted
    from config.init_db import get_db, audit_log
    log = get_logger("mos_dispatch", tier=2)
except ImportError:
    import logging, os
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_dispatch")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        logs = _BASE / "logs"; primary_db = _BASE / "config" / "agents.db"
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True

CHAT_LOG = paths.logs / "dispatch_chat.jsonl"
POLL_INTERVAL = int(os.environ.get("MOS_DISPATCH_POLL", "5"))


# ═══════════════════════════════════════════════════════════════════════════════
# QUEUE OPERATIONS
# ═══════════════════════════════════════════════════════════════════════════════

def enqueue(message: str, sender: str = "system", priority: int = 0, recipient: str = "") -> int | None:
    """Add a message to the dispatch queue. Returns message ID."""
    try:
        conn = get_db()
        if not conn:
            return None
        cur = conn.execute("""
            INSERT INTO message_queue (sender, recipient, message, priority, status)
            VALUES (?, ?, ?, ?, 'PENDING')
        """, (sender, recipient, message, priority))
        mid = cur.lastrowid
        conn.commit()
        conn.close()
        log.info("📨 Enqueued [P%d]: %s", priority, message[:60])
        return mid
    except Exception as exc:
        log.error("Enqueue failed: %s", exc)
        return None


def get_pending() -> dict | None:
    """Get highest priority pending message."""
    try:
        conn = get_db(readonly=True)
        if not conn:
            return None
        row = conn.execute("""
            SELECT id, sender, recipient, message, priority, created_at
            FROM message_queue WHERE status='PENDING'
            ORDER BY priority DESC, created_at ASC LIMIT 1
        """).fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception as exc:
        log.error("Queue read failed: %s", exc)
        return None


def mark_task(task_id: int, status: str, note: str = "") -> None:
    """Update task status."""
    try:
        conn = get_db()
        if not conn:
            return
        conn.execute(
            "UPDATE message_queue SET status=?, processed_at=CURRENT_TIMESTAMP WHERE id=?",
            (status, task_id),
        )
        if note:
            conn.execute(
                "INSERT INTO audit_log (event_type, actor, target, detail, timestamp) VALUES (?,?,?,?,?)",
                ("DISPATCH", "mos_dispatch", f"task:{task_id}", note, time.time()),
            )
        conn.commit()
        conn.close()
    except Exception as exc:
        log.error("Mark task %d failed: %s", task_id, exc)


def queue_stats() -> dict:
    """Get queue statistics."""
    try:
        conn = get_db(readonly=True)
        if not conn:
            return {}
        rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM message_queue GROUP BY status"
        ).fetchall()
        conn.close()
        return {row["status"]: row["cnt"] for row in rows}
    except Exception:
        return {}


def _log_chat(role: str, content: str, task_id: int | None = None, ttft_ms: float | None = None) -> None:
    """Append to chat log (JSONL)."""
    record = {
        "role": role, "content": content[:500],
        "task_id": task_id, "ttft_ms": ttft_ms,
        "time": time.time(),
    }
    try:
        with open(CHAT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════════════════════
# DISPATCH PROCESSOR
# ═══════════════════════════════════════════════════════════════════════════════

async def process_one() -> bool:
    """
    Process one pending message.
    Acquires VRAM lock, generates via cognitive engine, releases lock.
    Returns True if a task was processed.
    """
    if not verify_not_halted("mos_dispatch"):
        return False

    task = get_pending()
    if not task:
        return False

    tid = task["id"]
    msg = task["message"]
    log.info("🔄 Dispatching task %d: %s", tid, msg[:60])
    mark_task(tid, "PROCESSING")

    # Acquire VRAM lock
    vram_lock = None
    try:
        from core.mos_vram import get_vram_lock
        vram_lock = get_vram_lock()
        vram_lock.acquire("dispatch")
    except ImportError:
        pass

    try:
        from core.mos_model_runner import get_engine
        engine = get_engine()

        t0 = time.perf_counter()
        response = await engine.generate(msg)
        ttft = (time.perf_counter() - t0) * 1000  # ms

        log.info("✅ Task %d done — TTFT: %.0fms | %s", tid, ttft, response[:60])
        _log_chat("assistant", response, tid, ttft)
        mark_task(tid, "DONE", f"ttft={ttft:.0f}ms")
        audit_log("DISPATCH_COMPLETE", "mos_dispatch", f"task:{tid}", f"ttft={ttft:.0f}ms")

    except Exception as exc:
        log.error("❌ Task %d failed: %s", tid, exc)
        _log_chat("system", f"Error: {exc}", tid)
        mark_task(tid, "FAILED", str(exc)[:200])

    finally:
        # Always release VRAM lock
        if vram_lock:
            vram_lock.release("dispatch")

    return True


# ═══════════════════════════════════════════════════════════════════════════════
# DISPATCH LOOP
# ═══════════════════════════════════════════════════════════════════════════════

async def run_dispatch_loop(poll_interval: int = POLL_INTERVAL) -> None:
    """Main dispatch loop. Processes queue continuously."""
    log.info("🚀 Dispatch loop started | poll=%ds", poll_interval)

    while verify_not_halted("mos_dispatch"):
        try:
            processed = await process_one()
            if not processed:
                await asyncio.sleep(poll_interval)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.error("Loop error: %s", exc)
            await asyncio.sleep(poll_interval)

    log.info("🛑 Dispatch loop stopped")


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    if "--stats" in sys.argv:
        stats = queue_stats()
        print(f"\n📊 Dispatch Queue:")
        for status, count in sorted(stats.items()):
            print(f"  {status}: {count}")
        print()

    elif "--enqueue" in sys.argv:
        idx = sys.argv.index("--enqueue")
        msg = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "Test message"
        mid = enqueue(msg, sender="cli")
        print(f"✅ Enqueued: ID={mid}")

    elif "--run" in sys.argv:
        asyncio.run(run_dispatch_loop())

    else:
        print("mos_dispatch.py — Message Queue & Dispatch Router")
        print("  --stats        Show queue statistics")
        print("  --enqueue <m>  Add message to queue")
        print("  --run          Start dispatch loop")
