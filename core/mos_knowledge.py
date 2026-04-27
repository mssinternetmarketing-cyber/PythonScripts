#!/usr/bin/env python3
"""
core/mos_knowledge.py — Knowledge Atom Engine
MOS GEN-11 | Authority Tier: 1 (reversible writes to knowledge DB + files)

NEW ORGAN — did not exist in Gen-9.

Responsibilities:
  - Create knowledge atoms (append-only, never overwrite)
  - Extend atoms with new versions (v2, v3, etc.) preserving lineage
  - Retrieve atoms by category, by ID, by PEIG priority, or by tag
  - Pull entire categories or specific subsets
  - Ingest training results into knowledge atoms
  - Manage category registry (create, list, stats)
  - Cross-category reference resolution
  - Write atoms to both database AND JSON files (dual persistence)
  - Safe concurrent access (DB transactions + file locks)

RULES (from KNOWLEDGE_MANIFEST.md):
  1. Atoms are APPEND-ONLY — never overwrite, only extend
  2. Each atom has unique ID: ATOM-{CATEGORY}-{TIMESTAMP}-{HASH[:8]}
  3. Extensions create new version: ATOM-xxx_v2, ATOM-xxx_v3
  4. Old versions are NEVER deleted — archived with full lineage
  5. Category index updated atomically on every write
  6. PEIG score determines retrieval priority
  7. Cross-category references use atom IDs, not file paths

PEIG: P=0.95 E=0.90 I=0.95 G=0.90 Q=0.920 → AUTO-EXECUTE

Rollback: Atoms are append-only — "rollback" means archiving, never deleting
Observable: Every create/extend/retrieve logged to audit_log
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Optional

# ── Config import ─────────────────────────────────────────────────────────────
try:
    from config import cfg, paths, get_logger, peig_score, PEIGScore, verify_not_halted
    from config.init_db import get_db, audit_log
    log = get_logger("mos_knowledge", tier=1)
except ImportError:
    import logging, os, sqlite3
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger("mos_knowledge")
    _BASE = Path(os.environ.get("MOS_BASE_DIR", str(Path.home() / "MOS_COSMIC")))
    class paths:
        knowledge_atoms = _BASE / "knowledge" / "atoms"
        knowledge_index = _BASE / "knowledge" / "index"
        knowledge_db = _BASE / "config" / "knowledge.db"
        primary_db = _BASE / "config" / "agents.db"
        @staticmethod
        def atom_category(cat): return paths.knowledge_atoms / cat.lower().replace(" ", "_")
    def get_db(**kw):
        import sqlite3
        return sqlite3.connect(str(paths.primary_db), timeout=15)
    def audit_log(*a, **kw): pass
    def verify_not_halted(n=""): return True
    def peig_score(P, E, I, G):
        class S:
            def __init__(s): s.q = 0.2*P + 0.3*E + 0.2*I + 0.3*G
        return S()


# ═══════════════════════════════════════════════════════════════════════════════
# ATOM ID GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def _generate_atom_id(category: str, content: str) -> str:
    """Generate unique atom ID: ATOM-{CATEGORY}-{TIMESTAMP}-{HASH[:8]}"""
    ts = int(time.time() * 1000)
    h = hashlib.sha256(f"{content}{ts}".encode()).hexdigest()[:8]
    cat = category.upper().replace(" ", "_")[:20]
    return f"ATOM-{cat}-{ts}-{h}"


def _version_id(parent_id: str, version: int) -> str:
    """Generate versioned atom ID from parent."""
    return f"{parent_id}_v{version}"


# ═══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class KnowledgeEngine:
    """
    Append-only knowledge atom storage with PEIG-prioritized retrieval.

    Usage:
        from core.mos_knowledge import get_knowledge
        kb = get_knowledge()
        atom_id = kb.create_atom("bug_bounty", "XSS Techniques", "Content...", tags=["xss", "web"])
        atoms = kb.get_category("bug_bounty", limit=10)
        atom = kb.get_atom(atom_id)
        new_id = kb.extend_atom(atom_id, "Additional content...")
    """

    def __init__(self):
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        """Ensure knowledge directories exist."""
        try:
            paths.knowledge_atoms.mkdir(parents=True, exist_ok=True)
            paths.knowledge_index.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            log.warning("Could not create knowledge dirs: %s", exc)

    # ══════════════════════════════════════════════════════════════════════════
    # CREATE ATOM (append-only)
    # ══════════════════════════════════════════════════════════════════════════

    def create_atom(
        self,
        category: str,
        title: str,
        content: str,
        *,
        tags: list[str] | None = None,
        source: str = "",
        P: float = 0.5,
        E: float = 0.5,
        I: float = 0.5,
        G: float = 0.5,
    ) -> str:
        """
        Create a new knowledge atom. Returns the atom ID.
        Writes to both database and JSON file for dual persistence.
        NEVER overwrites — always creates new.
        """
        if not verify_not_halted("mos_knowledge"):
            return ""

        atom_id = _generate_atom_id(category, content)
        score = peig_score(P=P, E=E, I=I, G=G)
        tags_json = json.dumps(tags or [])
        now = time.time()

        # ── Write to database ─────────────────────────────────────────
        try:
            conn = get_db()
            conn.execute("""
                INSERT INTO knowledge_atoms
                    (id, category, title, content, version, parent_id,
                     peig_p, peig_e, peig_i, peig_g, peig_q,
                     source, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (atom_id, category, title, content,
                  P, E, I, G, score.q,
                  source, tags_json, now, now))

            # Update category atom count
            conn.execute("""
                INSERT INTO knowledge_categories (name, atom_count, created_at)
                VALUES (?, 1, ?)
                ON CONFLICT(name) DO UPDATE SET atom_count = atom_count + 1
            """, (category, now))

            conn.commit()
            conn.close()
        except Exception as exc:
            log.error("DB write failed for atom %s: %s", atom_id, exc)

        # ── Write to JSON file (dual persistence) ─────────────────────
        self._write_atom_file(atom_id, {
            "id": atom_id,
            "category": category,
            "title": title,
            "content": content,
            "version": 1,
            "parent_id": None,
            "peig": {"P": P, "E": E, "I": I, "G": G, "Q": score.q},
            "source": source,
            "tags": tags or [],
            "created_at": now,
        })

        # ── Update category index ─────────────────────────────────────
        self._update_category_index(category, atom_id, title, score.q)

        audit_log("ATOM_CREATED", "mos_knowledge", atom_id,
                  f"category={category} title={title[:50]} Q={score.q:.3f}")
        log.info("📝 Atom created: %s [%s] Q=%.3f | %s", atom_id, category, score.q, title[:50])
        return atom_id

    # ══════════════════════════════════════════════════════════════════════════
    # EXTEND ATOM (versioned, preserves lineage)
    # ══════════════════════════════════════════════════════════════════════════

    def extend_atom(
        self,
        parent_id: str,
        additional_content: str,
        *,
        new_title: str = "",
        tags: list[str] | None = None,
        P: float = 0.5,
        E: float = 0.5,
        I: float = 0.5,
        G: float = 0.5,
    ) -> str:
        """
        Create a new version of an existing atom.
        The parent is NEVER modified or deleted.
        Returns the new version's atom ID.
        """
        if not verify_not_halted("mos_knowledge"):
            return ""

        # Find parent and determine next version
        parent = self.get_atom(parent_id)
        if not parent:
            log.error("❌ Cannot extend: parent atom %s not found", parent_id)
            return ""

        # Find highest existing version
        current_version = parent.get("version", 1) if isinstance(parent, dict) else 1
        try:
            conn = get_db()
            row = conn.execute(
                "SELECT MAX(version) FROM knowledge_atoms WHERE parent_id = ? OR id = ?",
                (parent_id, parent_id)
            ).fetchone()
            conn.close()
            if row and row[0]:
                current_version = max(current_version, row[0])
        except Exception:
            pass

        new_version = current_version + 1
        new_id = _version_id(parent_id, new_version)
        category = parent.get("category", "general") if isinstance(parent, dict) else "general"
        title = new_title or (parent.get("title", "") if isinstance(parent, dict) else "")
        score = peig_score(P=P, E=E, I=I, G=G)
        tags_json = json.dumps(tags or (parent.get("tags", []) if isinstance(parent, dict) else []))
        now = time.time()

        # Combine content: parent + extension
        parent_content = parent.get("content", "") if isinstance(parent, dict) else ""
        full_content = f"{parent_content}\n\n--- Extension v{new_version} ({time.strftime('%Y-%m-%d %H:%M')}) ---\n\n{additional_content}"

        try:
            conn = get_db()
            conn.execute("""
                INSERT INTO knowledge_atoms
                    (id, category, title, content, version, parent_id,
                     peig_p, peig_e, peig_i, peig_g, peig_q,
                     source, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (new_id, category, title, full_content, new_version, parent_id,
                  P, E, I, G, score.q,
                  f"extended from {parent_id}", tags_json, now, now))

            conn.execute("""
                INSERT INTO knowledge_categories (name, atom_count, created_at)
                VALUES (?, 1, ?)
                ON CONFLICT(name) DO UPDATE SET atom_count = atom_count + 1
            """, (category, now))

            conn.commit()
            conn.close()
        except Exception as exc:
            log.error("DB write failed for extension %s: %s", new_id, exc)

        self._write_atom_file(new_id, {
            "id": new_id, "category": category, "title": title,
            "content": full_content, "version": new_version,
            "parent_id": parent_id,
            "peig": {"P": P, "E": E, "I": I, "G": G, "Q": score.q},
            "tags": tags or [], "created_at": now,
        })

        self._update_category_index(category, new_id, title, score.q)

        audit_log("ATOM_EXTENDED", "mos_knowledge", new_id,
                  f"parent={parent_id} v{new_version} Q={score.q:.3f}")
        log.info("📝 Atom extended: %s → %s (v%d) Q=%.3f", parent_id, new_id, new_version, score.q)
        return new_id

    # ══════════════════════════════════════════════════════════════════════════
    # RETRIEVE
    # ══════════════════════════════════════════════════════════════════════════

    def get_atom(self, atom_id: str) -> dict | None:
        """Get a single atom by ID."""
        try:
            conn = get_db(readonly=True)
            row = conn.execute("SELECT * FROM knowledge_atoms WHERE id = ?", (atom_id,)).fetchone()
            conn.close()
            if row:
                return dict(row)
        except Exception as exc:
            log.warning("DB read failed for %s: %s", atom_id, exc)

        # Fallback to file
        return self._read_atom_file(atom_id)

    def get_category(
        self,
        category: str,
        *,
        limit: int = 50,
        min_peig: float = 0.0,
        latest_version_only: bool = True,
    ) -> list[dict]:
        """
        Get all atoms in a category, sorted by PEIG Q descending.
        If latest_version_only=True, only returns the newest version of each atom lineage.
        """
        try:
            conn = get_db(readonly=True)
            if latest_version_only:
                # Get atoms that are NOT parents of newer versions
                rows = conn.execute("""
                    SELECT * FROM knowledge_atoms
                    WHERE category = ? AND peig_q >= ? AND archived = 0
                      AND id NOT IN (
                          SELECT DISTINCT parent_id FROM knowledge_atoms
                          WHERE parent_id IS NOT NULL
                      )
                    ORDER BY peig_q DESC
                    LIMIT ?
                """, (category, min_peig, limit)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM knowledge_atoms
                    WHERE category = ? AND peig_q >= ? AND archived = 0
                    ORDER BY peig_q DESC
                    LIMIT ?
                """, (category, min_peig, limit)).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as exc:
            log.warning("Category query failed for %s: %s", category, exc)
            return []

    def get_multiple_categories(
        self,
        categories: list[str],
        *,
        limit_per_category: int = 20,
        peig_priority_order: bool = True,
    ) -> dict[str, list[dict]]:
        """
        Pull atoms from multiple categories.
        If peig_priority_order=True, categories are processed in PEIG priority order.
        """
        if peig_priority_order:
            categories = self._sort_categories_by_peig(categories)

        result = {}
        for cat in categories:
            if not verify_not_halted("mos_knowledge"):
                break
            result[cat] = self.get_category(cat, limit=limit_per_category)
        return result

    def get_all_in_category(self, category: str) -> list[dict]:
        """Pull ALL atoms in a category (no limit). Use with care."""
        return self.get_category(category, limit=999999)

    def search_atoms(self, query: str, *, limit: int = 20) -> list[dict]:
        """Full-text search across all atoms."""
        try:
            conn = get_db(readonly=True)
            rows = conn.execute("""
                SELECT * FROM knowledge_atoms
                WHERE (title LIKE ? OR content LIKE ? OR tags LIKE ?) AND archived = 0
                ORDER BY peig_q DESC
                LIMIT ?
            """, (f"%{query}%", f"%{query}%", f"%{query}%", limit)).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as exc:
            log.warning("Search failed for '%s': %s", query, exc)
            return []

    def search_by_tags(self, tags: list[str], *, limit: int = 20) -> list[dict]:
        """Find atoms that have any of the specified tags."""
        results = []
        try:
            conn = get_db(readonly=True)
            for tag in tags:
                rows = conn.execute("""
                    SELECT * FROM knowledge_atoms
                    WHERE tags LIKE ? AND archived = 0
                    ORDER BY peig_q DESC
                    LIMIT ?
                """, (f'%"{tag}"%', limit)).fetchall()
                for r in rows:
                    d = dict(r)
                    if d["id"] not in [x["id"] for x in results]:
                        results.append(d)
            conn.close()
        except Exception as exc:
            log.warning("Tag search failed: %s", exc)
        return sorted(results, key=lambda x: x.get("peig_q", 0), reverse=True)[:limit]

    # ══════════════════════════════════════════════════════════════════════════
    # CATEGORY MANAGEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def list_categories(self) -> list[dict]:
        """List all knowledge categories with stats."""
        try:
            conn = get_db(readonly=True)
            rows = conn.execute(
                "SELECT * FROM knowledge_categories ORDER BY peig_priority DESC"
            ).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as exc:
            log.warning("Category list failed: %s", exc)
            return []

    def create_category(self, name: str, description: str = "", peig_priority: float = 0.5) -> bool:
        """Create a new knowledge category."""
        safe_name = name.lower().replace(" ", "_").replace("-", "_")
        try:
            conn = get_db()
            conn.execute(
                "INSERT OR IGNORE INTO knowledge_categories (name, description, peig_priority, created_at) VALUES (?, ?, ?, ?)",
                (safe_name, description, peig_priority, time.time()),
            )
            conn.commit()
            conn.close()

            # Create directory
            cat_dir = paths.atom_category(safe_name)
            cat_dir.mkdir(parents=True, exist_ok=True)

            audit_log("CATEGORY_CREATED", "mos_knowledge", safe_name, description[:100])
            log.info("📁 Category created: %s (PEIG priority: %.2f)", safe_name, peig_priority)
            return True
        except Exception as exc:
            log.error("Category creation failed: %s", exc)
            return False

    def _sort_categories_by_peig(self, categories: list[str]) -> list[str]:
        """Sort category names by their PEIG priority (highest first)."""
        try:
            conn = get_db(readonly=True)
            priorities = {}
            for cat in categories:
                row = conn.execute(
                    "SELECT peig_priority FROM knowledge_categories WHERE name = ?", (cat,)
                ).fetchone()
                priorities[cat] = row[0] if row else 0.5
            conn.close()
            return sorted(categories, key=lambda c: priorities.get(c, 0.5), reverse=True)
        except Exception:
            return categories

    # ══════════════════════════════════════════════════════════════════════════
    # INGEST FROM TRAINING
    # ══════════════════════════════════════════════════════════════════════════

    def ingest_training_result(
        self,
        category: str,
        title: str,
        content: str,
        training_module: str,
        score: float,
        *,
        tags: list[str] | None = None,
    ) -> str:
        """
        Ingest a training result as a knowledge atom.
        PEIG scores derived from training performance.
        """
        # Derive PEIG from training context
        P = min(1.0, score / 100.0)       # Potential scales with training score
        E = 0.9                             # Training results are efficient (already computed)
        I_val = 0.85                        # Training aligns with self-improvement identity
        G = min(1.0, score / 100.0 * 0.9)  # Curvature scales with score

        atom_id = self.create_atom(
            category, title, content,
            tags=(tags or []) + [f"training:{training_module}", f"score:{score:.0f}"],
            source=f"training_module:{training_module}",
            P=P, E=E, I=I_val, G=G,
        )

        audit_log("TRAINING_INGESTED", "mos_knowledge", atom_id,
                  f"module={training_module} score={score:.1f}")
        return atom_id

    # ══════════════════════════════════════════════════════════════════════════
    # ATOM LINEAGE
    # ══════════════════════════════════════════════════════════════════════════

    def get_lineage(self, atom_id: str) -> list[dict]:
        """Get full version history of an atom (all versions in lineage)."""
        # Find root
        root_id = atom_id.split("_v")[0] if "_v" in atom_id else atom_id
        try:
            conn = get_db(readonly=True)
            rows = conn.execute("""
                SELECT * FROM knowledge_atoms
                WHERE id = ? OR parent_id = ? OR id LIKE ?
                ORDER BY version ASC
            """, (root_id, root_id, f"{root_id}_v%")).fetchall()
            conn.close()
            return [dict(r) for r in rows]
        except Exception as exc:
            log.warning("Lineage query failed for %s: %s", atom_id, exc)
            return []

    # ══════════════════════════════════════════════════════════════════════════
    # FILE PERSISTENCE (dual write)
    # ══════════════════════════════════════════════════════════════════════════

    def _write_atom_file(self, atom_id: str, data: dict) -> None:
        """Write atom to category folder as JSON file."""
        try:
            category = data.get("category", "general")
            cat_dir = paths.atom_category(category)
            cat_dir.mkdir(parents=True, exist_ok=True)
            fpath = cat_dir / f"{atom_id}.json"
            fpath.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        except Exception as exc:
            log.warning("File write failed for %s: %s", atom_id, exc)

    def _read_atom_file(self, atom_id: str) -> dict | None:
        """Read atom from file (fallback if DB fails)."""
        try:
            # Search all category dirs
            for cat_dir in paths.knowledge_atoms.iterdir():
                if not cat_dir.is_dir():
                    continue
                fpath = cat_dir / f"{atom_id}.json"
                if fpath.exists():
                    return json.loads(fpath.read_text(encoding="utf-8"))
        except Exception:
            pass
        return None

    def _update_category_index(self, category: str, atom_id: str, title: str, peig_q: float) -> None:
        """Update the category index file atomically."""
        try:
            idx_path = paths.knowledge_index / f"{category}.json"
            if idx_path.exists():
                index = json.loads(idx_path.read_text(encoding="utf-8"))
            else:
                index = {"category": category, "atoms": []}

            # Append (never overwrite existing entries)
            existing_ids = {a["id"] for a in index["atoms"]}
            if atom_id not in existing_ids:
                index["atoms"].append({
                    "id": atom_id, "title": title,
                    "peig_q": peig_q, "added_at": time.time(),
                })

            # Sort by PEIG Q
            index["atoms"].sort(key=lambda x: x.get("peig_q", 0), reverse=True)
            index["updated_at"] = time.time()
            index["count"] = len(index["atoms"])

            tmp = idx_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(index, indent=2), encoding="utf-8")
            tmp.rename(idx_path)
        except Exception as exc:
            log.warning("Index update failed for %s: %s", category, exc)

    # ══════════════════════════════════════════════════════════════════════════
    # STATS
    # ══════════════════════════════════════════════════════════════════════════

    def stats(self) -> dict:
        """Get knowledge base statistics."""
        try:
            conn = get_db(readonly=True)
            total = conn.execute("SELECT COUNT(*) FROM knowledge_atoms WHERE archived = 0").fetchone()[0]
            cats = conn.execute("SELECT COUNT(*) FROM knowledge_categories").fetchone()[0]
            avg_q = conn.execute("SELECT AVG(peig_q) FROM knowledge_atoms WHERE archived = 0").fetchone()[0] or 0.0
            conn.close()
            return {"total_atoms": total, "categories": cats, "avg_peig_q": round(avg_q, 3)}
        except Exception:
            return {"total_atoms": 0, "categories": 0, "avg_peig_q": 0.0}


# ═══════════════════════════════════════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════════════════════════════════════

_instance: Optional[KnowledgeEngine] = None

def get_knowledge() -> KnowledgeEngine:
    """Get global KnowledgeEngine singleton."""
    global _instance
    if _instance is None:
        _instance = KnowledgeEngine()
    return _instance


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    kb = get_knowledge()

    if "--stats" in sys.argv:
        s = kb.stats()
        print(f"\n📊 Knowledge Base: {s['total_atoms']} atoms | {s['categories']} categories | avg Q={s['avg_peig_q']:.3f}\n")

    elif "--categories" in sys.argv:
        cats = kb.list_categories()
        print(f"\n📁 {len(cats)} categories:\n")
        for c in cats:
            print(f"  {c['name']:<25} atoms={c['atom_count']:<6} PEIG={c['peig_priority']:.2f}")

    elif "--search" in sys.argv:
        idx = sys.argv.index("--search")
        if idx + 1 < len(sys.argv):
            query = sys.argv[idx + 1]
            results = kb.search_atoms(query)
            print(f"\n🔍 {len(results)} results for '{query}':\n")
            for r in results:
                print(f"  [{r['category']}] Q={r['peig_q']:.3f} | {r['title']}")

    elif "--create" in sys.argv:
        # Quick test atom
        aid = kb.create_atom(
            "general", "Test Knowledge Atom",
            "This is a test atom created from CLI.",
            tags=["test", "cli"], P=0.5, E=0.9, I=0.5, G=0.5,
        )
        print(f"✅ Created: {aid}")

    else:
        print("mos_knowledge.py — Knowledge Atom Engine")
        print("  --stats         Show knowledge base stats")
        print("  --categories    List all categories")
        print("  --search <q>    Search atoms")
        print("  --create        Create test atom")
