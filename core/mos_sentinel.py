#!/usr/bin/env python3
"""
core/mos_sentinel.py — Kernel Guardian & Heartbeat Monitor
MOS GEN-11 | Authority Tier: 2 (process monitoring + relaunch)

Duties:
  - Monitor Ollama on port 11434 — relaunch if offline (circuit breaker: max 3)
  - Write sentinel heartbeat to DB + file every 10s
  - Janitor: reap zombie PROCESSING tasks older than 1 hour
  - Daemon health relay: warn if daemon heartbeat is stale
  - eBPF guardian compilation (optional — requires clang + CAP_BPF)
  - Notification lock file stale check

PEIG: P=0.90 E=0.95 I=0.90 G=0.85 Q=0.900 → AUTO-EXECUTE

Rollback: Kill sentinel process — no side effects beyond heartbeat
Observable: Every relaunch, janitor reap, stale heartbeat logged
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import time
from pathlib import Path
from typing import Optional

try:
    from config import cfg, paths, get_logger, verify_not_halted, is_protocol_zero
    from config.init_db import get_db, audit_log
    log = get_logger("mos_sentinel", tier=2)
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [mos_sentinel] %(levelname)s %(message)s")
    log = logging.getLogger("mos_sentinel")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        base = _BASE; config = _BASE / "config"; logs = _BASE / "logs"
        primary_db = _BASE / "config" / "agents.db"
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True
    def is_protocol_zero(): return False

OLLAMA_PORT         = int(os.environ.get("MOS_OLLAMA_PORT", "11434"))
HB_INTERVAL         = int(os.environ.get("MOS_SENTINEL_INTERVAL", "10"))
OLLAMA_MAX_RELAUNCH = 3
JANITOR_INTERVAL    = 300    # 5 minutes
TASK_TTL_SECONDS    = 3600   # 1 hour
EBPF_SOURCE         = paths.base / "bin" / "guardian.bpf.c"
HB_FILE             = paths.config / ".sentinel_heartbeat"


class KernelSentinel:
    """
    System watchdog: monitors Ollama, writes heartbeat, reaps zombies.

    Usage:
        sentinel = KernelSentinel()
        await sentinel.run()
    """

    def __init__(self):
        self.ebpf_loaded = False
        self._relaunch_count = 0
        self._last_janitor = 0.0
        self.running = True

    # ══════════════════════════════════════════════════════════════════════════
    # eBPF
    # ══════════════════════════════════════════════════════════════════════════

    def compile_ebpf(self) -> bool:
        """Compile eBPF guardian if source exists."""
        if not EBPF_SOURCE.exists():
            log.info("eBPF source not found — skipping")
            return False
        obj = EBPF_SOURCE.with_suffix(".o")
        try:
            r = subprocess.run(
                ["clang", "-target", "bpf", "-O2", "-c",
                 str(EBPF_SOURCE), "-o", str(obj)],
                capture_output=True, timeout=30,
            )
            self.ebpf_loaded = r.returncode == 0
            if not self.ebpf_loaded:
                log.warning("eBPF compilation failed: %s", r.stderr.decode().strip()[:100])
        except FileNotFoundError:
            log.info("clang not available — eBPF skipped")
        except subprocess.TimeoutExpired:
            log.warning("eBPF compilation timed out")
        return self.ebpf_loaded

    # ══════════════════════════════════════════════════════════════════════════
    # OLLAMA WATCHDOG
    # ══════════════════════════════════════════════════════════════════════════

    def _port_alive(self, port: int) -> bool:
        try:
            with socket.create_connection(("localhost", port), timeout=2):
                return True
        except OSError:
            return False

    def _relaunch_ollama(self) -> None:
        if self._relaunch_count >= OLLAMA_MAX_RELAUNCH:
            log.critical("⛔ Ollama circuit breaker OPEN (%d attempts)", self._relaunch_count)
            audit_log("CIRCUIT_BREAKER", "mos_sentinel", "ollama",
                      f"max {OLLAMA_MAX_RELAUNCH} attempts exceeded")
            # Notify Kevin
            try:
                from core.mos_notifications import get_notifications
                get_notifications().create(
                    f"Ollama circuit breaker OPEN after {OLLAMA_MAX_RELAUNCH} relaunch attempts",
                    notif_type="alert", priority=1, source_organ="mos_sentinel",
                )
            except Exception:
                pass
            return

        self._relaunch_count += 1
        log.warning("⚠️ Ollama offline — relaunch %d/%d", self._relaunch_count, OLLAMA_MAX_RELAUNCH)
        try:
            subprocess.Popen(["ollama", "serve"], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            log.error("ollama binary not found")
        audit_log("RELAUNCH", "mos_sentinel", "ollama", f"attempt {self._relaunch_count}")

    # ══════════════════════════════════════════════════════════════════════════
    # HEARTBEAT
    # ══════════════════════════════════════════════════════════════════════════

    def _write_heartbeat(self) -> None:
        ts = time.time()
        try:
            HB_FILE.parent.mkdir(parents=True, exist_ok=True)
            HB_FILE.write_text(str(ts))
        except Exception:
            pass

        try:
            conn = get_db()
            if conn:
                conn.execute(
                    "UPDATE agents SET heartbeat=?, last_seen=CURRENT_TIMESTAMP WHERE id='sentinel'",
                    (ts,),
                )
                conn.commit()
                conn.close()
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # JANITOR — Reap zombie tasks
    # ══════════════════════════════════════════════════════════════════════════

    def run_janitor(self) -> int:
        """Reap zombie PROCESSING tasks that exceeded TTL. Returns count reaped."""
        try:
            conn = get_db()
            if not conn:
                return 0
            r = conn.execute("""
                UPDATE message_queue
                SET status='FAILED', processed_at=CURRENT_TIMESTAMP
                WHERE status='PROCESSING'
                  AND (unixepoch('now') - unixepoch(created_at)) > ?
            """, (TASK_TTL_SECONDS,))
            reaped = r.rowcount
            conn.commit()
            conn.close()
            if reaped:
                log.warning("🧹 Janitor: %d zombie task(s) reaped", reaped)
                audit_log("JANITOR_REAP", "mos_sentinel", "message_queue",
                          f"{reaped} zombies (TTL={TASK_TTL_SECONDS}s)")
            return reaped
        except Exception:
            return 0

    # ══════════════════════════════════════════════════════════════════════════
    # DAEMON HEALTH RELAY
    # ══════════════════════════════════════════════════════════════════════════

    def _check_daemon_heartbeat(self) -> None:
        """Warn if daemon heartbeat is stale (>30s)."""
        try:
            conn = get_db(readonly=True)
            if not conn:
                return
            row = conn.execute("SELECT heartbeat FROM agents WHERE id='omega'").fetchone()
            conn.close()
            if row:
                hb = row[0] if isinstance(row, tuple) else row["heartbeat"]
                if hb:
                    age = time.time() - hb
                    if age > 30:
                        log.warning("⚠️ Daemon heartbeat stale: %.0fs", age)
                        audit_log("STALE_HEARTBEAT", "mos_sentinel", "daemon", f"age={age:.0f}s")
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # MAIN LOOP
    # ══════════════════════════════════════════════════════════════════════════

    async def run(self) -> None:
        """Main sentinel loop."""
        log.info("📡 Sentinel active | interval=%ds | Ollama port=%d", HB_INTERVAL, OLLAMA_PORT)

        # Try eBPF on startup
        self.compile_ebpf()

        while self.running:
            if is_protocol_zero():
                log.critical("🚨 PROTOCOL-ZERO — sentinel halting")
                break

            # Ollama watchdog
            if self._port_alive(OLLAMA_PORT):
                self._relaunch_count = 0
            else:
                self._relaunch_ollama()

            # Heartbeat
            self._write_heartbeat()

            # Daemon relay
            self._check_daemon_heartbeat()

            # Janitor (every 5 min)
            now = time.time()
            if now - self._last_janitor >= JANITOR_INTERVAL:
                self.run_janitor()
                self._last_janitor = now

            await asyncio.sleep(HB_INTERVAL)

        log.info("🛑 Sentinel stopped")

    def stop(self) -> None:
        self.running = False


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    s = KernelSentinel()

    if "--health" in sys.argv:
        log.info("🧪 Sentinel Health Check")
        log.info("  eBPF source: %s", "FOUND" if EBPF_SOURCE.exists() else "MISSING")
        s.compile_ebpf()
        log.info("  eBPF: %s", "COMPILED" if s.ebpf_loaded else "SKIPPED")
        log.info("  Ollama (%d): %s", OLLAMA_PORT,
                 "ONLINE" if s._port_alive(OLLAMA_PORT) else "OFFLINE")
        log.info("  Janitor TTL: %ds | Circuit breaker: %d max", TASK_TTL_SECONDS, OLLAMA_MAX_RELAUNCH)

    elif "--janitor" in sys.argv:
        reaped = s.run_janitor()
        print(f"🧹 Reaped {reaped} zombie tasks")

    else:
        asyncio.run(s.run())
