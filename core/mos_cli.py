#!/usr/bin/env python3
"""
core/mos_cli.py — Unified CLI Entry Point
MOS GEN-11 | Authority Tier: 0-2 (varies by command)

The single command that does everything:
    mos <command> [args]

All modes accessible. All organs reachable. Clean output.

PEIG: P=0.90 E=0.95 I=0.95 G=0.95 Q=0.940 → AUTO-EXECUTE

Usage:
    mos                     # Startup announce (default)
    mos health              # Pre-flight health check
    mos mode <MODE>         # Switch system mode
    mos notify              # Show pending notifications
    mos status              # Full system status
    mos hunt --recon <d>    # Passive recon on domain
    mos train --list        # List training modules
    mos evolve --status     # Evolution engine status
    mos kb --stats          # Knowledge base stats
    mos db-stats            # Database table counts
    mos git-commit [msg]    # Stage + commit + push
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

# Ensure project root on sys.path
BASE_DIR = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("MOS_BASE_DIR", str(BASE_DIR))


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "announce"

    # Route to handler
    handlers = {
        "announce":     cmd_announce,
        "health":       cmd_health,
        "status":       cmd_status,
        "mode":         cmd_mode,
        "notify":       cmd_notify,
        "notifications": cmd_notify,
        "hunt":         cmd_hunt,
        "train":        cmd_train,
        "evolve":       cmd_evolve,
        "kb":           cmd_knowledge,
        "knowledge":    cmd_knowledge,
        "db-stats":     cmd_db_stats,
        "daemon":       cmd_daemon,
        "dispatch":     cmd_dispatch,
        "sentinel":     cmd_sentinel,
        "gpu":          cmd_gpu,
        "vram":         cmd_vram,
        "git-commit":   cmd_git_commit,
        "git-status":   cmd_git_status,
        "chmod":        cmd_chmod,
        "help":         cmd_help,
        "--help":       cmd_help,
        "-h":           cmd_help,
    }

    handler = handlers.get(cmd, cmd_unknown)
    handler(args[1:] if len(args) > 1 else [])


# ═══════════════════════════════════════════════════════════════════════════════
# COMMANDS
# ═══════════════════════════════════════════════════════════════════════════════

def cmd_announce(args):
    """Startup announce — show current system state."""
    async def _run():
        from core.mos_context import get_context
        ctx = get_context()
        await ctx.load()
        await ctx.startup_announce()
    asyncio.run(_run())


def cmd_health(args):
    """Pre-flight health check."""
    from core.mos_daemon import health_check
    health_check()


def cmd_status(args):
    """Full system status."""
    async def _run():
        from core.mos_context import get_context
        ctx = get_context()
        await ctx.load()
        await ctx.startup_announce()

        # Notifications
        notifs = ctx.pending_notifications()
        if notifs:
            print(f"📬 {len(notifs)} pending notification(s)")

        # Work queue
        wq = ctx._atom.get("work_queue", [])
        pending_work = [w for w in wq if w.get("status") == "pending"]
        if pending_work:
            print(f"📋 {len(pending_work)} task(s) in work queue")

        # Evolution
        evo = ctx._atom.get("evolution", {})
        if evo.get("cycle_number", 0) > 0:
            print(f"🧬 Evolution: cycle {evo['cycle_number']} (score: {evo.get('audit_score', 0):.1f})")

        # Training
        trn = ctx._atom.get("training", {})
        if trn.get("active_module"):
            print(f"🎯 Training: {trn['active_module']} ({trn.get('progress_pct', 0):.0f}%)")

    asyncio.run(_run())


def cmd_mode(args):
    """Switch system mode."""
    if not args:
        print("Usage: mos mode <MODE>")
        print("Modes: WORK RESEARCH QUANTUM_RESEARCH GITHUB_DEV TRAINING")
        print("       SELF_EVOLUTION DREAM CONVERSATION PLAYGROUND SLEEP IDLE")
        return

    async def _run():
        from core.mos_context import get_context
        ctx = get_context()
        await ctx.load()
        mode = args[0].upper()
        reason = " ".join(args[1:]) if len(args) > 1 else "CLI mode switch"
        ok = ctx.set_mode(mode, reason=reason)
        if ok:
            await ctx.save()
            print(f"✅ Mode → {mode}")
        else:
            print(f"❌ Invalid transition to {mode} from {ctx.mode}")

    asyncio.run(_run())


def cmd_notify(args):
    """Show/manage notifications."""
    if args and args[0] == "resolve" and len(args) >= 2:
        from core.mos_notifications import get_notifications
        ne = get_notifications()
        resp = " ".join(args[2:]) if len(args) > 2 else ""
        ne.resolve(args[1], response=resp)
        print(f"✅ Resolved: {args[1]}")
    else:
        from core.mos_notifications import get_notifications
        ne = get_notifications()
        print(ne.display_pending())


def cmd_hunt(args):
    """Bug bounty hunting commands."""
    if not args:
        print("Usage: mos hunt --recon <domain>")
        print("       mos hunt --tools")
        return

    from core.mos_hunter import get_hunter
    hunter = get_hunter()

    if "--tools" in args:
        tools = hunter.check_tools()
        print(f"\n🔧 Tools:")
        for t, ok in sorted(tools.items()):
            print(f"  {'✅' if ok else '❌'} {t}")
        print()
    elif "--recon" in args:
        idx = args.index("--recon")
        domain = args[idx + 1] if idx + 1 < len(args) else ""
        if domain:
            asyncio.run(hunter.passive_recon(domain))
        else:
            print("Usage: mos hunt --recon <domain>")


def cmd_train(args):
    """Training engine commands."""
    from core.mos_training import get_training
    trainer = get_training()

    if "--list" in args or not args:
        active = trainer.active_modules()
        done = trainer.completed_modules()
        print(f"\n📋 Training: {len(active)} active, {len(done)} completed")
        for m in active:
            print(trainer.module_summary(m.id))
        for m in done:
            print(trainer.module_summary(m.id))
    elif "--create" in args:
        idx = args.index("--create")
        name = args[idx + 1] if idx + 1 < len(args) else "New Module"
        module = trainer.create_module(name, f"Train: {name}", category="general",
                                       components=["Component A", "Component B"])
        print(f"✅ Created: {module.id}")


def cmd_evolve(args):
    """Evolution engine commands."""
    from core.mos_evolution import get_evolution
    evo = get_evolution()

    if "--status" in args or not args:
        print(f"\n🧬 Evolution Engine")
        print(f"  Cycle:    {evo.current_cycle}")
        print(f"  Phase:    {evo.phase.value}")
        improving = evo.is_improving()
        trend = "📈" if improving else ("📉" if improving is False else "❓")
        print(f"  Trend:    {trend}")
    elif "--sandbox" in args:
        cycle = evo.start_cycle()
        evo.archive_current()
        evo.copy_to_sandbox()
        print(f"✅ Sandbox ready: cycle {cycle}")
    elif "--audit" in args:
        result = evo.audit_sandbox()
        print(f"\n🔍 Audit: {result}")
        for c in result.checks: print(f"  {c}")
        for f in result.failures: print(f"  {f}")


def cmd_knowledge(args):
    """Knowledge base commands."""
    from core.mos_knowledge import get_knowledge
    kb = get_knowledge()

    if "--stats" in args or not args:
        s = kb.stats()
        print(f"\n📊 Knowledge: {s['total_atoms']} atoms | {s['categories']} categories | avg Q={s['avg_peig_q']:.3f}")
    elif "--categories" in args:
        cats = kb.list_categories()
        print(f"\n📁 {len(cats)} categories:")
        for c in cats:
            print(f"  {c['name']:<25} atoms={c['atom_count']:<6} PEIG={c['peig_priority']:.2f}")
    elif "--search" in args:
        idx = args.index("--search")
        q = args[idx + 1] if idx + 1 < len(args) else ""
        if q:
            results = kb.search_atoms(q)
            print(f"\n🔍 {len(results)} results for '{q}':")
            for r in results:
                print(f"  [{r['category']}] Q={r['peig_q']:.3f} | {r['title']}")


def cmd_db_stats(args):
    """Database table counts."""
    try:
        from config.init_db import get_db
        conn = get_db(readonly=True)
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        print(f"\n📊 Database Tables:")
        for row in tables:
            name = row[0] if isinstance(row, tuple) else row["name"]
            count = conn.execute(f"SELECT COUNT(*) FROM [{name}]").fetchone()[0]
            print(f"  {name:<25} {count:>8} rows")
        conn.close()
    except Exception as exc:
        print(f"❌ DB error: {exc}")


def cmd_daemon(args):
    """Start the daemon."""
    from core.mos_daemon import run_daemon
    asyncio.run(run_daemon())


def cmd_dispatch(args):
    """Start dispatch loop."""
    from core.mos_dispatch import run_dispatch_loop
    asyncio.run(run_dispatch_loop())


def cmd_sentinel(args):
    """Start sentinel."""
    from core.mos_sentinel import KernelSentinel
    s = KernelSentinel()
    if "--health" in args:
        print(f"  eBPF: {'FOUND' if (BASE_DIR / 'bin' / 'guardian.bpf.c').exists() else 'MISSING'}")
        print(f"  Ollama: {'ONLINE' if s._port_alive(11434) else 'OFFLINE'}")
    else:
        asyncio.run(s.run())


def cmd_gpu(args):
    """GPU status."""
    from core.mos_daemon import gpu_snapshot
    gpu = gpu_snapshot()
    if gpu:
        print(f"\n🎮 GPU: {gpu['temp_c']}°C | VRAM {gpu['vram_used_mb']}/{gpu['vram_free_mb']}MB | Util {gpu['gpu_util_pct']}%\n")
    else:
        print("⚠️ GPU: nvidia-smi unavailable")


def cmd_vram(args):
    """VRAM status."""
    from core.mos_vram import read_vram, get_vram_lock
    snap = read_vram()
    lock = get_vram_lock()
    print(f"\n🎮 VRAM ({snap.source}): {snap.free_mb}MB free / {snap.total_mb}MB | "
          f"Pressure: {snap.pressure_level} | Lock: {'🔒' if lock.is_locked else '🔓'}\n")


def cmd_git_commit(args):
    """Stage, commit, and push."""
    msg = " ".join(args) if args else f"MOS Gen-11 update {time.strftime('%Y-%m-%d %H:%M')}"
    os.chdir(BASE_DIR)
    subprocess.run(["git", "add", "-A"])
    subprocess.run(["git", "commit", "-m", msg])
    subprocess.run(["git", "push", "origin", "main"])
    print(f"✅ Committed and pushed: {msg}")


def cmd_git_status(args):
    """Show git status."""
    os.chdir(BASE_DIR)
    subprocess.run(["git", "status", "--short"])


def cmd_chmod(args):
    """Permission management."""
    chmod_script = BASE_DIR / "bin" / "mos-chmod"
    if chmod_script.exists():
        subprocess.run(["bash", str(chmod_script)] + args)
    else:
        print("mos-chmod not found. Run cleanup_for_gen11.sh first.")


def cmd_help(args):
    """Show help."""
    print("""
╔══════════════════════════════════════════════════════════════╗
║  MOS Gen-11 — Unified Command Reference                      ║
╚══════════════════════════════════════════════════════════════╝

  mos                       Startup announce (default)
  mos health                Pre-flight health check
  mos status                Full system status
  mos mode <MODE>           Switch system mode

  mos notify                Show pending notifications
  mos notify resolve <ID>   Resolve a notification

  mos hunt --tools          Check hunting tool availability
  mos hunt --recon <domain> Run passive recon

  mos train --list          List training modules
  mos train --create <name> Create training module

  mos evolve --status       Evolution engine status
  mos evolve --sandbox      Create evolution sandbox
  mos evolve --audit        Audit current sandbox

  mos kb --stats            Knowledge base statistics
  mos kb --categories       List knowledge categories
  mos kb --search <query>   Search knowledge atoms

  mos db-stats              Database table counts
  mos gpu                   GPU temperature + VRAM
  mos vram                  VRAM pressure + lock status

  mos daemon                Start homeostatic daemon
  mos dispatch              Start message dispatch loop
  mos sentinel              Start kernel sentinel

  mos git-commit [message]  Stage + commit + push
  mos git-status            Show git status
  mos chmod <args>          Permission management
""")


def cmd_unknown(args):
    print(f"❓ Unknown command: {sys.argv[1] if len(sys.argv) > 1 else '?'}")
    print("   Run 'mos help' for available commands.")


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    main()
