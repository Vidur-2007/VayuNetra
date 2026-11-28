"""Agent tools (B1): typed, deterministic functions returning data + Evidence[] with provenance, all via ports.

`TOOLS` is the shared registry (agents, assistant, MCP server); `call(name, **args)` runs one and times it.
"""
from . import air, context, regulations, weather  # noqa: F401  (registers the tools)
from .base import TOOLS, ToolOutput, ToolSpec, call

__all__ = ["TOOLS", "ToolOutput", "ToolSpec", "call"]
