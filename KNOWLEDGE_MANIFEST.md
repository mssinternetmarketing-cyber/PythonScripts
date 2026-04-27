# Knowledge Atom Manifest — Gen-11
## Rules
1. Atoms are APPEND-ONLY — never overwrite, only extend
2. Each atom ID: ATOM-{CATEGORY}-{TIMESTAMP}-{HASH[:8]}
3. Extensions create new version: ATOM-xxx_v2, v3, etc.
4. Old versions NEVER deleted — archived with full lineage
5. Category index updated atomically on every write
6. PEIG score determines retrieval priority
7. Cross-category references use atom IDs not file paths
8. AI can pull single atoms, category sets, or all atoms in priority order
9. Priority order determined by PEIG dynamics
10. Knowledge atoms can be ingested from training results
