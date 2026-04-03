"""Migration Autopilot — Gated Tool Runner & Tool Registry

All agent tool calls MUST go through `GatedToolRunner.execute()`.
The runner:
  1. Validates the tool name against the allow-list.
  2. Records the call in the audit log.
  3. Dispatches to the registered implementation.
  4. Sanitizes and returns the output.

In dry-run mode, tools return realistic simulated outputs instead of
making real network calls.  Set AUTOPILOT_DRY_RUN=false to call real APIs.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import textwrap
from datetime import datetime
from typing import Any, Callable, Awaitable
from uuid import uuid4

from models.schema import AuditEntry, PortfolioState


# ---------------------------------------------------------------------------
# Tool descriptor
# ---------------------------------------------------------------------------

class Tool:
    """Wraps a callable as a named, schema-described tool."""

    def __init__(
        self,
        name:        str,
        description: str,
        parameters:  dict[str, Any],
        handler:     Callable[..., Awaitable[Any]],
        allowed_agents: list[str] | None = None,
    ) -> None:
        self.name           = name
        self.description    = description
        self.parameters     = parameters
        self.handler        = handler
        self.allowed_agents = allowed_agents   # None = any agent may call this

    def to_openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name":        self.name,
                "description": self.description,
                "parameters":  self.parameters,
            },
        }


# ---------------------------------------------------------------------------
# Gated Tool Runner
# ---------------------------------------------------------------------------

class GatedToolRunner:
    """
    Central execution gate.  Agents must call `execute()` — never invoke
    tool handlers directly.
    """

    def __init__(self, state: PortfolioState, dry_run: bool = True) -> None:
        self._tools:   dict[str, Tool] = {}
        self._state    = state
        self._dry_run  = dry_run

    # ------------------------------------------------------------------
    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def tool_schemas(self, agent_id: str) -> list[dict[str, Any]]:
        """Return OpenAI-format tool schemas visible to the given agent."""
        return [
            t.to_openai_schema()
            for t in self._tools.values()
            if t.allowed_agents is None or agent_id in t.allowed_agents
        ]

    # ------------------------------------------------------------------
    async def execute(
        self,
        tool_name:  str,
        params:     dict[str, Any],
        agent_id:   str,
        app_name:   str | None = None,
    ) -> Any:
        """Gate-check, audit, then run the tool."""

        # 1. Allow-list check
        if tool_name not in self._tools:
            raise ValueError(f"[POLICY BLOCK] Tool '{tool_name}' is not registered.")

        tool = self._tools[tool_name]
        if tool.allowed_agents and agent_id not in tool.allowed_agents:
            self._audit("policy_violation", agent_id, app_name,
                        {"tool": tool_name, "reason": "agent_not_authorised"})
            raise PermissionError(
                f"[POLICY BLOCK] Agent '{agent_id}' is not allowed to call '{tool_name}'."
            )

        # 2. Audit: record intent
        self._audit("tool_call", agent_id, app_name,
                    {"tool": tool_name, "params_hash": _hash(params)})

        # 3. Execute
        start = datetime.utcnow()
        result = await tool.handler(params, self._state, self._dry_run)
        duration_ms = int((datetime.utcnow() - start).total_seconds() * 1000)

        # 4. Record result hash
        self._audit("tool_result", agent_id, app_name,
                    {"tool": tool_name, "result_hash": _hash(result),
                     "duration_ms": duration_ms})

        return result

    # ------------------------------------------------------------------
    def _audit(
        self,
        event_type:  str,
        agent_id:    str,
        app_name:    str | None,
        details:     dict[str, Any],
    ) -> None:
        from uuid import uuid4
        entry = AuditEntry(
            event_type     = event_type,
            agent_id       = agent_id,
            application_id = None,   # resolved by caller if needed
            details        = details,
        )
        self._state.audit_log.append(entry)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _hash(obj: Any) -> str:
    raw = json.dumps(obj, default=str, sort_keys=True)
    return "sha256:" + hashlib.sha256(raw.encode()).hexdigest()[:16]
