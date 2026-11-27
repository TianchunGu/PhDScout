"""PhDScout Research Group Intelligence V1 (RGI V1) - runtime analysis layer.

NON-CANONICAL. This package is an execution/analysis view only:

- It never writes canonical state (Advisor / School / Evidence / Decision /
  Contact / Profile) and never calls `git add`.
- It never decides what an Advisor studies, and it never turns graph topology
  into a relation fact. `GRAPH DISCOVERS STRUCTURE; EVIDENCE EXPLAINS
  RELATION` - relation labels are consumed from an explicit, evidence-backed
  overlay manifest, never inferred from clustering.

Canonical scope / state for this track lives in
`99-System/Research-Group-Intelligence-V1.md`.
"""

__all__ = ["model"]
