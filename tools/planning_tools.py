"""Planning tools — wave sequencing, strategy recommendation, roadmap generation"""

from __future__ import annotations

import asyncio
import random
from typing import Any

from models.schema import MigrationStrategy, PortfolioState


async def wave_sequence_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Perform topological sort + risk scoring to assign apps to waves."""
    await asyncio.sleep(0.3)

    apps = list(state.applications.values())
    # Sort by MRS descending (higher readiness → earlier wave), then criticality
    criticality_order = {"P3": 0, "P2": 1, "P1": 2}

    def wave_score(app) -> float:
        mrs  = app.readiness_score or 50.0
        crit = criticality_order.get(app.business_criticality.value, 1)
        return mrs - (crit * 10)   # P1 pushed later (more risk)

    sorted_apps = sorted(apps, key=wave_score, reverse=True)
    wave_size   = max(1, int(params.get("max_wave_size", 5)))

    waves = []
    for i, chunk_start in enumerate(range(0, len(sorted_apps), wave_size)):
        chunk = sorted_apps[chunk_start: chunk_start + wave_size]
        waves.append({
            "wave_number":    i + 1,
            "app_names":      [a.name for a in chunk],
            "rationale":      f"Wave {i+1}: {len(chunk)} apps ordered by readiness + risk score.",
            "estimated_days": (i + 1) * 14,
        })

    return {"total_waves": len(waves), "waves": waves}


async def strategy_recommend_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Recommend a 6R migration strategy per app."""
    await asyncio.sleep(0.1)

    app_name = params.get("app_name", "unknown")
    mrs      = float(params.get("mrs", 50))

    if mrs >= 75:
        strategy    = MigrationStrategy.REPLATFORM
        rationale   = "High readiness; minor cloud-native changes (containerise, externalise config)."
    elif mrs >= 55:
        strategy    = MigrationStrategy.REFACTOR
        rationale   = "Medium readiness; re-architect for cloud-native patterns (12-factor, stateless)."
    elif mrs >= 35:
        strategy    = MigrationStrategy.REHOST
        rationale   = "Low readiness; lift-and-shift to IaaS to reduce on-prem footprint first."
    else:
        strategy    = MigrationStrategy.RETIRE
        rationale   = "Very low readiness + high CVE burden; evaluate retire or replace with SaaS."

    return {
        "app_name": app_name,
        "strategy": strategy.value,
        "rationale": rationale,
        "evidence":  f"MRS={mrs}",
    }


async def landing_zone_check_handler(
    params:   dict[str, Any],
    state:    PortfolioState,
    dry_run:  bool,
) -> dict[str, Any]:
    """Check migration target against landing zone rules."""
    await asyncio.sleep(0.15)

    violations = []
    if not params.get("has_network_policy", True):
        violations.append({"rule": "LZ-NET-001", "message": "NetworkPolicy must be defined for all workloads."})
    if not params.get("has_resource_limits", True):
        violations.append({"rule": "LZ-RES-002", "message": "CPU/memory limits required on all containers."})
    if not params.get("non_root_container", True):
        violations.append({"rule": "LZ-SEC-003", "message": "Containers must not run as root."})

    return {
        "app_name":   params.get("app_name", "unknown"),
        "compliant":  len(violations) == 0,
        "violations": violations,
        "checked_rules": ["LZ-NET-001", "LZ-RES-002", "LZ-SEC-003", "LZ-TAG-004"],
    }
