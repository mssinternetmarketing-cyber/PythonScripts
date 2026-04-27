#!/usr/bin/env python3
"""
core/mos_notifications.py — Kevin's Inquiry Queue
MOS GEN-11 | Authority Tier: 1 (reversible writes to notifications/ + DB)

NEW ORGAN — did not exist in Gen-9.

This is the "clean tab" — Kevin sees ONLY what needs a response.
No noise. No system logs. No status updates. Just actionable items.

The AI writes here when it genuinely needs Kevin, then goes to do
something else productive while waiting. Kevin responds when ready.

Notification Types:
  - inquiry:   AI has a question that blocks a specific task
  - approval:  Tier 2+ action needs Kevin's explicit OK
  - alert:     Something important happened (finding, error, milestone)
  - info:      Non-blocking update Kevin might want to know

Priority: 1 (critical/urgent) → 10 (low/whenever)

PEIG: P=0.85 E=0.95 I=0.90 G=0.80 Q=0.880 → FLAG_FOR_REVIEW

Rollback: Delete notification files + DB rows (idempotent)
Observable: Every notification create/resolve logged
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Optional

try:
    from config import cfg, paths, get_logger, verify_not_halted
    from config.init_db import get_db, audit_log
    log = get_logger("mos_notifications", tier=1)
except ImportError:
    import logging, os, sqlite3
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_notifications")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        notifications = _BASE / "notifications"
        notifications_pending = _BASE / "notifications" / "pending"
        notifications_resolved = _BASE / "notifications" / "resolved"
        primary_db = _BASE / "config" / "agents.db"
    def get_db(**kw):
        return sqlite3.connect(str(paths.primary_db), timeout=15)
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True


# ═══════════════════════════════════════════════════════════════════════════════
# NOTIFICATION TYPES
# ═══════════════════════════════════════════════════════════════════════════════

VALID_TYPES = {"inquiry", "approval", "alert", "info"}
PRIORITY_LABELS = {
    1: "🔴 CRITICAL", 2: "🟠 URGENT", 3: "🟡 HIGH",
    4: "🔵 NORMAL", 5: "🔵 NORMAL", 6: "🟢 LOW",
    7: "🟢 LOW", 8: "⚪ WHENEVER", 9: "⚪ WHENEVER", 10: "⚪ WHENEVER",
}


# ═══════════════════════════════════════════════════════════════════════════════
# NOTIFICATION ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class NotificationEngine:
    """
    Kevin's inquiry queue. Clean, priority-sorted, dual-persisted.

    Usage:
        from core.mos_notifications import get_notifications
        notifs = get_notifications()

        # AI creates a notification
        nid = notifs.create("Need approval for active scan on target.com",
                           notif_type="approval", priority=1)

        # Kevin views pending
        pending = notifs.pending()

        # Kevin resolves
        notifs.resolve(nid, response="Approved, go ahead")

        # AI checks if there's a response
        response = notifs.get_response(nid)
    """

    def __init__(self):
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        try:
            paths.notifications_pending.mkdir(parents=True, exist_ok=True)
            paths.notifications_resolved.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            log.warning("Could not create notification dirs: %s", exc)

    # ══════════════════════════════════════════════════════════════════════════
    # CREATE
    # ══════════════════════════════════════════════════════════════════════════

    def create(
        self,
        message: str,
        *,
        notif_type: str = "inquiry",
        priority: int = 5,
        context: str = "",
        source_organ: str = "system",
        task_id: str = "",
    ) -> str:
        """
        Create a notification for Kevin. Returns notification ID.
        Writes to both DB and file for dual persistence.
        """
        if not verify_not_halted("mos_notifications"):
            return ""

        if notif_type not in VALID_TYPES:
            notif_type = "info"
        priority = max(1, min(10, priority))

        nid = f"NOTIF-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"

        notif = {
            "id":           nid,
            "type":         notif_type,
            "message":      message,
            "priority":     priority,
            "context":      context,
            "source_organ": source_organ,
            "task_id":      task_id,
            "created_at":   time.time(),
            "resolved":     False,
            "response":     None,
            "resolved_at":  None,
        }

        # DB write
        try:
            conn = get_db()
            conn.execute("""
                INSERT OR IGNORE INTO notifications (id, type, message, priority, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (nid, notif_type, message, priority, time.time()))
            conn.commit()
            conn.close()
        except Exception as exc:
            log.warning("DB write failed for notification %s: %s", nid, exc)

        # File write
        try:
            fpath = paths.notifications_pending / f"{nid}.json"
            fpath.write_text(json.dumps(notif, indent=2, default=str), encoding="utf-8")
        except Exception as exc:
            log.warning("File write failed for %s: %s", nid, exc)

        label = PRIORITY_LABELS.get(priority, "🔵 NORMAL")
        log.info("📬 [%s] P%d %s: %s", notif_type, priority, label, message[:60])
        audit_log("NOTIFICATION_CREATED", source_organ, nid,
                  f"[{notif_type}] P{priority}: {message[:80]}")

        return nid

    # ══════════════════════════════════════════════════════════════════════════
    # RESOLVE
    # ══════════════════════════════════════════════════════════════════════════

    def resolve(self, notif_id: str, response: str = "") -> bool:
        """
        Mark a notification as resolved with Kevin's response.
        Moves file from pending/ to resolved/.
        """
        now = time.time()

        # DB update
        try:
            conn = get_db()
            conn.execute("""
                UPDATE notifications SET resolved = 1, response = ?, resolved_at = ?
                WHERE id = ?
            """, (response, now, notif_id))
            conn.commit()
            conn.close()
        except Exception as exc:
            log.warning("DB resolve failed for %s: %s", notif_id, exc)

        # Move file
        try:
            src = paths.notifications_pending / f"{notif_id}.json"
            dst = paths.notifications_resolved / f"{notif_id}.json"

            if src.exists():
                data = json.loads(src.read_text(encoding="utf-8"))
                data["resolved"] = True
                data["response"] = response
                data["resolved_at"] = now
                dst.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
                src.unlink()
            elif dst.exists():
                # Already resolved
                pass
            else:
                # Create resolved file from DB data
                data = {"id": notif_id, "resolved": True, "response": response, "resolved_at": now}
                dst.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        except Exception as exc:
            log.warning("File move failed for %s: %s", notif_id, exc)

        log.info("✅ Notification resolved: %s | response: %s", notif_id, response[:60] if response else "(none)")
        audit_log("NOTIFICATION_RESOLVED", "kevin", notif_id, response[:100] if response else "")
        return True

    # ══════════════════════════════════════════════════════════════════════════
    # QUERY
    # ══════════════════════════════════════════════════════════════════════════

    def pending(self, *, notif_type: str = "", max_results: int = 50) -> list[dict]:
        """
        Get all pending notifications, sorted by priority (1=highest).
        This is what Kevin sees — clean, no noise.
        """
        results = []

        # Try DB first
        try:
            conn = get_db(readonly=True)
            if notif_type:
                rows = conn.execute("""
                    SELECT * FROM notifications
                    WHERE resolved = 0 AND type = ?
                    ORDER BY priority ASC, created_at ASC
                    LIMIT ?
                """, (notif_type, max_results)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM notifications
                    WHERE resolved = 0
                    ORDER BY priority ASC, created_at ASC
                    LIMIT ?
                """, (max_results,)).fetchall()
            conn.close()
            results = [dict(r) for r in rows]
        except Exception:
            pass

        # Fallback/supplement with files
        if not results:
            results = self._read_pending_files(max_results)

        return results

    def pending_count(self) -> int:
        """Quick count of pending notifications."""
        try:
            conn = get_db(readonly=True)
            count = conn.execute("SELECT COUNT(*) FROM notifications WHERE resolved = 0").fetchone()[0]
            conn.close()
            return count
        except Exception:
            try:
                return len(list(paths.notifications_pending.glob("NOTIF-*.json")))
            except Exception:
                return 0

    def get_response(self, notif_id: str) -> str | None:
        """
        Check if Kevin has responded to a notification.
        Returns the response text, or None if not yet resolved.
        AI calls this to check if it can proceed.
        """
        try:
            conn = get_db(readonly=True)
            row = conn.execute(
                "SELECT response, resolved FROM notifications WHERE id = ?", (notif_id,)
            ).fetchone()
            conn.close()
            if row and row["resolved"]:
                return row["response"] or ""
        except Exception:
            pass

        # File fallback
        try:
            rpath = paths.notifications_resolved / f"{notif_id}.json"
            if rpath.exists():
                data = json.loads(rpath.read_text(encoding="utf-8"))
                if data.get("resolved"):
                    return data.get("response", "")
        except Exception:
            pass

        return None

    def get_by_id(self, notif_id: str) -> dict | None:
        """Get full notification by ID."""
        try:
            conn = get_db(readonly=True)
            row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notif_id,)).fetchone()
            conn.close()
            if row:
                return dict(row)
        except Exception:
            pass
        return None

    def pending_approvals(self) -> list[dict]:
        """Get only approval-type notifications (Tier 2+ actions waiting)."""
        return self.pending(notif_type="approval")

    def _read_pending_files(self, limit: int = 50) -> list[dict]:
        """Read pending notifications from files."""
        results = []
        try:
            for fpath in sorted(paths.notifications_pending.glob("NOTIF-*.json")):
                if len(results) >= limit:
                    break
                try:
                    data = json.loads(fpath.read_text(encoding="utf-8"))
                    if not data.get("resolved"):
                        results.append(data)
                except Exception:
                    continue
        except Exception:
            pass
        return sorted(results, key=lambda x: (x.get("priority", 10), x.get("created_at", 0)))

    # ══════════════════════════════════════════════════════════════════════════
    # DISPLAY (for terminal/UI)
    # ══════════════════════════════════════════════════════════════════════════

    def display_pending(self) -> str:
        """Format pending notifications for display."""
        notifs = self.pending()
        if not notifs:
            return "\n✅ No pending notifications.\n"

        lines = [
            "",
            "╔══════════════════════════════════════════════════════════════╗",
            f"║  📬 PENDING NOTIFICATIONS: {len(notifs):<34}║",
            "╠══════════════════════════════════════════════════════════════╣",
        ]

        for n in notifs:
            p = n.get("priority", 5)
            label = PRIORITY_LABELS.get(p, "🔵")
            ntype = n.get("type", "info").upper()
            msg = str(n.get("message", ""))[:50]
            nid = n.get("id", "???")
            lines.append(f"║  {label} [{ntype:8}] {msg:<38}║")
            lines.append(f"║    ID: {nid:<54}║")

        lines.append("╚══════════════════════════════════════════════════════════════╝")
        lines.append("")
        return "\n".join(lines)

    # ══════════════════════════════════════════════════════════════════════════
    # CLEANUP
    # ══════════════════════════════════════════════════════════════════════════

    def cleanup_old(self, days: int = 30) -> int:
        """Archive resolved notifications older than N days."""
        cutoff = time.time() - (days * 86400)
        removed = 0
        try:
            conn = get_db()
            result = conn.execute(
                "DELETE FROM notifications WHERE resolved = 1 AND resolved_at < ?",
                (cutoff,)
            )
            removed = result.rowcount
            conn.commit()
            conn.close()
        except Exception:
            pass

        # Clean files too
        try:
            for fpath in paths.notifications_resolved.glob("NOTIF-*.json"):
                try:
                    data = json.loads(fpath.read_text(encoding="utf-8"))
                    if data.get("resolved_at", 0) < cutoff:
                        fpath.unlink()
                        removed += 1
                except Exception:
                    continue
        except Exception:
            pass

        if removed:
            log.info("🧹 Cleaned %d old notifications", removed)
        return removed


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[NotificationEngine] = None

def get_notifications() -> NotificationEngine:
    """Get global NotificationEngine singleton."""
    global _instance
    if _instance is None:
        _instance = NotificationEngine()
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    ne = get_notifications()

    if "--pending" in sys.argv or len(sys.argv) == 1:
        print(ne.display_pending())

    elif "--create" in sys.argv:
        idx = sys.argv.index("--create")
        msg = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "Test notification"
        nid = ne.create(msg, notif_type="inquiry", priority=5, source_organ="cli")
        print(f"✅ Created: {nid}")

    elif "--resolve" in sys.argv:
        idx = sys.argv.index("--resolve")
        nid = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        resp = sys.argv[idx + 2] if idx + 2 < len(sys.argv) else ""
        if nid:
            ne.resolve(nid, response=resp)
            print(f"✅ Resolved: {nid}")
        else:
            print("Usage: --resolve <NOTIF-ID> [response]")

    elif "--count" in sys.argv:
        print(f"📬 Pending: {ne.pending_count()}")

    elif "--cleanup" in sys.argv:
        removed = ne.cleanup_old()
        print(f"🧹 Removed {removed} old notifications")

    else:
        print("mos_notifications.py — Kevin's Inquiry Queue")
        print("  --pending           Show pending notifications")
        print("  --create <msg>      Create test notification")
        print("  --resolve <id> [r]  Resolve notification")
        print("  --count             Count pending")
        print("  --cleanup           Remove old resolved")
