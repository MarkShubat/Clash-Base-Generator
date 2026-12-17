"""Privileged simulator interface. Never pass raw snapshots to a policy."""
from .capital import CapitalEngine, Drop

__all__ = ["CapitalEngine", "Drop"]
