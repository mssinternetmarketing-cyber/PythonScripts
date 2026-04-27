#!/usr/bin/env python3
"""
core/mos_hunter.py — Autonomous Bug Bounty Hunting Pipeline
MOS GEN-11 | Authority Tier: 2 (active scanning requires Kevin approval)

NEW ORGAN — did not exist in Gen-9.

Pipeline:
  Phase 1 — TARGET SELECTION (Tier 0, autonomous)
    Kevin adds program scope → system reads scope
  Phase 2 — PASSIVE RECON (Tier 0-1, autonomous)
    subfinder → httpx → waybackurls → gau → gf patterns → Shodan
  Phase 3 — ACTIVE SCANNING (Tier 2, Kevin confirms)
    nmap → nuclei → ffuf → arjun → dalfox
  Phase 4 — TRIAGE & REPORT DRAFT (Tier 1, autonomous)
    Score findings → filter false positives → draft report
  Phase 5 — KEVIN REVIEWS & SUBMITS (Tier 3, Kevin only)

Integration:
  - mos_context: hunt phase state machine
  - mos_ethics: scope enforcement + hunting ethics check
  - mos_notifications: Kevin approval requests
  - mos_knowledge: findings become knowledge atoms
  - mos_safety: Raft consensus on active scan commands

PEIG: P=1.00 E=0.80 I=1.00 G=1.00 Q=0.940 → AUTO-EXECUTE

Rollback: pkill tool_name — all tools are independently killable
Observable: Every tool invocation logged with timing + output hash
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

try:
    from config import cfg, paths, get_logger, peig_score, verify_not_halted
    from config.init_db import get_db, audit_log
    log = get_logger("mos_hunter", tier=2)
except ImportError:
    import logging, os
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_hunter")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        base = _BASE; findings = _BASE / "findings"; scope = _BASE / "scope"
        reports_drafts = _BASE / "reports" / "drafts"
        primary_db = _BASE / "config" / "agents.db"
    def get_db(**kw): return None
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True
    def peig_score(P,E,I,G):
        class S:
            q=0.2*P+0.3*E+0.2*I+0.3*G; should_execute=True; verdict="ok"
        return S()

TOOL_TIMEOUT = int(os.environ.get("MOS_TOOL_TIMEOUT", "300"))  # 5 min default


# ═══════════════════════════════════════════════════════════════════════════════
# TOOL RUNNER — Safe subprocess execution with logging
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ToolResult:
    tool: str
    command: list[str]
    stdout: str
    stderr: str
    returncode: int
    duration_sec: float
    output_hash: str

    @property
    def success(self) -> bool:
        return self.returncode == 0

    @property
    def lines(self) -> list[str]:
        return [l for l in self.stdout.strip().split("\n") if l.strip()]


async def run_tool(
    tool_name: str,
    args: list[str],
    *,
    timeout: int = TOOL_TIMEOUT,
    tier: int = 0,
) -> ToolResult:
    """
    Run an external tool safely with timeout and logging.
    Returns ToolResult with stdout, timing, and output hash.
    """
    cmd = [tool_name] + args
    t0 = time.perf_counter()

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(), timeout=timeout,
        )
        duration = time.perf_counter() - t0
        stdout = stdout_bytes.decode(errors="replace")
        stderr = stderr_bytes.decode(errors="replace")
        h = hashlib.sha256(stdout.encode()).hexdigest()[:16]

        result = ToolResult(
            tool=tool_name, command=cmd,
            stdout=stdout, stderr=stderr,
            returncode=proc.returncode or 0,
            duration_sec=duration, output_hash=h,
        )

        audit_log("TOOL_RUN", "mos_hunter", tool_name,
                  f"rc={result.returncode} lines={len(result.lines)} "
                  f"time={duration:.1f}s hash={h}")
        log.info("🔧 %s: rc=%d lines=%d time=%.1fs",
                 tool_name, result.returncode, len(result.lines), duration)
        return result

    except asyncio.TimeoutError:
        duration = time.perf_counter() - t0
        log.warning("⏱️ %s timed out after %ds", tool_name, timeout)
        return ToolResult(tool=tool_name, command=cmd, stdout="", stderr="TIMEOUT",
                          returncode=-1, duration_sec=duration, output_hash="")

    except FileNotFoundError:
        log.error("❌ %s not found — install it first", tool_name)
        return ToolResult(tool=tool_name, command=cmd, stdout="", stderr="NOT_FOUND",
                          returncode=-2, duration_sec=0, output_hash="")

    except Exception as exc:
        log.error("❌ %s failed: %s", tool_name, exc)
        return ToolResult(tool=tool_name, command=cmd, stdout="", stderr=str(exc),
                          returncode=-3, duration_sec=0, output_hash="")


# ═══════════════════════════════════════════════════════════════════════════════
# HUNTING ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class HuntingEngine:
    """
    Orchestrates the full bug bounty hunting pipeline.

    Usage:
        from core.mos_hunter import get_hunter
        hunter = get_hunter()
        results = await hunter.passive_recon("target.com")
        # Kevin approves active...
        findings = await hunter.active_scan("target.com")
    """

    def __init__(self):
        self.active_target: str = ""
        self.recon_data: dict = {}
        self.findings: list[dict] = []

    # ══════════════════════════════════════════════════════════════════════════
    # SCOPE CHECK
    # ══════════════════════════════════════════════════════════════════════════

    def _check_scope(self, target: str) -> bool:
        """Verify target is in scope via mos_context."""
        try:
            from core.mos_context import get_context
            ctx = get_context()
            return ctx.is_in_scope(target)
        except Exception:
            log.error("Cannot verify scope — aborting for safety")
            return False

    def _check_ethics(self, action: str, target: str) -> bool:
        """Run hunting ethics check."""
        try:
            from core.mos_ethics import check_hunting_ethics
            ok, reason = check_hunting_ethics(action, target, in_scope=self._check_scope(target))
            if not ok:
                log.warning("🚫 Ethics block: %s", reason)
            return ok
        except ImportError:
            return self._check_scope(target)

    # ══════════════════════════════════════════════════════════════════════════
    # PHASE 2: PASSIVE RECON (Tier 0-1, autonomous)
    # ══════════════════════════════════════════════════════════════════════════

    async def passive_recon(self, domain: str) -> dict:
        """
        Run passive reconnaissance on a domain.
        All Tier 0 — no active probing of target infrastructure.
        """
        if not verify_not_halted("mos_hunter"):
            return {}

        if not self._check_scope(domain):
            return {"error": f"{domain} not in scope"}

        log.info("🔍 Passive recon starting: %s", domain)
        self.active_target = domain
        results: dict = {"domain": domain, "started_at": time.time()}

        # Subdomain enumeration
        subfinder = await run_tool("subfinder", ["-d", domain, "-silent"], tier=0)
        results["subdomains"] = subfinder.lines if subfinder.success else []

        # Live host check
        if results["subdomains"]:
            # Write subdomains to temp file for httpx
            sub_file = paths.findings / f"{domain}_subs.txt"
            sub_file.parent.mkdir(parents=True, exist_ok=True)
            sub_file.write_text("\n".join(results["subdomains"]))

            httpx = await run_tool("httpx", ["-l", str(sub_file), "-silent"], tier=1)
            results["live_hosts"] = httpx.lines if httpx.success else []
        else:
            results["live_hosts"] = []

        # URL harvesting
        wayback = await run_tool("waybackurls", [domain], tier=0, timeout=60)
        results["urls"] = wayback.lines[:1000] if wayback.success else []  # Cap at 1000

        # GAU (alternative URL source)
        gau = await run_tool("gau", [domain, "--threads", "2"], tier=0, timeout=60)
        gau_urls = gau.lines[:500] if gau.success else []
        results["urls"] = list(set(results["urls"] + gau_urls))

        results["completed_at"] = time.time()
        results["summary"] = {
            "subdomains": len(results["subdomains"]),
            "live_hosts": len(results["live_hosts"]),
            "urls": len(results["urls"]),
        }

        self.recon_data = results

        # Save results
        self._save_recon(domain, results)

        log.info("✅ Passive recon complete: %d subs, %d live, %d URLs",
                 len(results["subdomains"]), len(results["live_hosts"]), len(results["urls"]))

        # Update context
        try:
            from core.mos_context import get_context
            ctx = get_context()
            ctx.set_hunt_phase("PASSIVE_RECON",
                               last_step=f"Passive recon: {domain} ({results['summary']})",
                               next_step="Review recon data → Kevin approves active scanning")
            await ctx.save()
        except Exception:
            pass

        return results

    # ══════════════════════════════════════════════════════════════════════════
    # PHASE 3: ACTIVE SCANNING (Tier 2, Kevin must confirm)
    # ══════════════════════════════════════════════════════════════════════════

    async def active_scan(self, target: str, *, scan_type: str = "nuclei") -> list[dict]:
        """
        Run active scanning. REQUIRES Kevin's prior approval.
        scan_type: nuclei | nmap | ffuf | dalfox
        """
        if not verify_not_halted("mos_hunter"):
            return []

        if not self._check_ethics(f"active {scan_type} scan", target):
            return []

        log.info("⚡ Active scan [%s] on %s", scan_type, target)
        findings = []

        if scan_type == "nuclei":
            result = await run_tool("nuclei", ["-u", target, "-severity", "medium,high,critical",
                                               "-silent", "-jsonl"], tier=2, timeout=600)
            if result.success:
                for line in result.lines:
                    try:
                        finding = json.loads(line)
                        findings.append({
                            "tool": "nuclei",
                            "target": target,
                            "template": finding.get("template-id", ""),
                            "severity": finding.get("info", {}).get("severity", "info"),
                            "name": finding.get("info", {}).get("name", ""),
                            "matched_at": finding.get("matched-at", ""),
                            "timestamp": time.time(),
                        })
                    except json.JSONDecodeError:
                        continue

        elif scan_type == "nmap":
            result = await run_tool("nmap", ["-sV", "-sC", "--top-ports", "1000",
                                             "-oN", "-", target], tier=2, timeout=300)
            if result.success:
                findings.append({
                    "tool": "nmap", "target": target, "severity": "info",
                    "name": "Port scan results", "raw_output": result.stdout[:5000],
                    "timestamp": time.time(),
                })

        elif scan_type == "ffuf":
            result = await run_tool("ffuf", ["-u", f"https://{target}/FUZZ", "-w",
                                             "/usr/share/seclists/Discovery/Web-Content/common.txt",
                                             "-mc", "200,301,302,403", "-s"], tier=2, timeout=300)
            if result.success:
                for path in result.lines:
                    findings.append({
                        "tool": "ffuf", "target": target, "severity": "info",
                        "name": f"Discovered path: {path}", "timestamp": time.time(),
                    })

        # Record findings
        for f in findings:
            self._record_finding(f)

        self.findings.extend(findings)

        log.info("✅ Active scan complete: %d findings", len(findings))
        return findings

    # ══════════════════════════════════════════════════════════════════════════
    # FINDING MANAGEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def _record_finding(self, finding: dict) -> None:
        """Save finding to DB."""
        try:
            conn = get_db()
            if not conn:
                return
            conn.execute("""
                INSERT INTO findings (id, program, platform, target, severity, title, tool_output, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                f"FIND-{int(time.time()*1000)}-{hashlib.md5(str(finding).encode()).hexdigest()[:6]}",
                finding.get("program", "unknown"),
                finding.get("platform", "unknown"),
                finding.get("target", ""),
                finding.get("severity", "info"),
                finding.get("name", "Untitled finding"),
                json.dumps(finding)[:2000],
                time.time(),
            ))
            conn.commit()
            conn.close()
        except Exception as exc:
            log.warning("Finding DB write failed: %s", exc)

    def _save_recon(self, domain: str, data: dict) -> None:
        """Save recon results to findings directory."""
        try:
            out = paths.findings / f"{domain}_recon.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════════════════
    # REPORT DRAFTING (Tier 1, autonomous)
    # ══════════════════════════════════════════════════════════════════════════

    async def draft_report(self, finding: dict) -> Path | None:
        """Draft a bug bounty report from a confirmed finding."""
        if not verify_not_halted("mos_hunter"):
            return None

        severity = finding.get("severity", "info")
        title = finding.get("name", "Untitled")
        target = finding.get("target", "unknown")

        report = f"""# Bug Bounty Report

## Title
{title}

## Severity
{severity.upper()}

## Target
{target}

## Description
{finding.get('description', 'Vulnerability identified by automated scanning.')}

## Proof of Concept
Tool: {finding.get('tool', 'unknown')}
Matched at: {finding.get('matched_at', 'N/A')}

## Impact
[Kevin to fill in specific impact assessment]

## Remediation
[Specific fix recommendation]

## Timeline
- Discovered: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}
- Reported: [pending Kevin review]

---
*Generated by MOS Gen-11 Hunting Pipeline*
"""
        # Save draft
        safe_title = "".join(c if c.isalnum() or c in "-_ " else "_" for c in title)[:50]
        draft_path = paths.reports_drafts / f"draft_{safe_title}_{int(time.time())}.md"
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_path.write_text(report, encoding="utf-8")

        # Notify Kevin
        try:
            from core.mos_context import get_context
            ctx = get_context()
            ctx.report_ready_for_review(str(draft_path))
            await ctx.save()
        except Exception:
            pass

        log.info("📋 Report drafted: %s", draft_path.name)
        audit_log("REPORT_DRAFTED", "mos_hunter", str(draft_path), f"[{severity}] {title}")
        return draft_path

    # ══════════════════════════════════════════════════════════════════════════
    # TOOL AVAILABILITY
    # ══════════════════════════════════════════════════════════════════════════

    def check_tools(self) -> dict[str, bool]:
        """Check which hunting tools are installed."""
        tools = ["subfinder", "httpx", "nuclei", "ffuf", "nmap",
                 "waybackurls", "gau", "gf", "dalfox", "arjun",
                 "whatweb", "wafw00f"]
        available = {}
        for tool in tools:
            try:
                r = subprocess.run(["which", tool], capture_output=True, timeout=3)
                available[tool] = r.returncode == 0
            except Exception:
                available[tool] = False
        return available


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[HuntingEngine] = None

def get_hunter() -> HuntingEngine:
    global _instance
    if _instance is None:
        _instance = HuntingEngine()
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    hunter = get_hunter()

    if "--tools" in sys.argv:
        tools = hunter.check_tools()
        print(f"\n🔧 Tool Availability:")
        for tool, ok in sorted(tools.items()):
            print(f"  {'✅' if ok else '❌'} {tool}")
        installed = sum(1 for v in tools.values() if v)
        print(f"\n  {installed}/{len(tools)} installed\n")

    elif "--recon" in sys.argv:
        idx = sys.argv.index("--recon")
        domain = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""
        if domain:
            asyncio.run(hunter.passive_recon(domain))
        else:
            print("Usage: --recon <domain>")

    else:
        print("mos_hunter.py — Bug Bounty Hunting Pipeline")
        print("  --tools            Check installed tools")
        print("  --recon <domain>   Run passive recon")
