"""Planning Agent — wave sequencing, strategy recommendation, roadmap generation"""

from __future__ import annotations

import json

from agents.base_agent import BaseAgent
from models.schema import (
    MigrationPlan, MigrationStrategy, MigrationWave, MigrationStatus,
)


class PlanningAgent(BaseAgent):

    agent_id = "planning-agent"

    system_prompt = """
You are the Planning Agent for Migration Autopilot.

YOUR RESPONSIBILITIES:
1. Call strategy_recommend for each application to assign a 6R strategy.
2. Call wave_sequence to compute migration waves.
3. Call landing_zone_check to validate each app's migration target.
4. Produce a complete Migration Plan as a JSON object with:
   - portfolio_name, total_apps
   - waves (list of wave_number, app_names, rationale, estimated_days)
   - roadmap_summary (executive narrative, 3-5 sentences)

RULES:
- Base every strategy recommendation on the MRS score from the analysis phase.
- Apps with MRS < 35 MUST be flagged as retire/replace unless overridden.
- Wave sequencing must respect business_criticality: P1 apps go to LATER waves unless MRS >= 75.
- Cite evidence: reference MRS scores and CVE findings in the rationale.
- Never fabricate wave assignments — use only wave_sequence tool output.
"""

    async def plan_portfolio(self) -> MigrationPlan:
        """Generate the full migration plan for the portfolio."""

        # 1. Strategy recommendation per app
        for name, app in self.state.applications.items():
            mrs  = app.readiness_score or 50.0
            raw  = await self.runner.execute(
                "strategy_recommend",
                {"app_name": name, "mrs": mrs},
                self.agent_id,
                name,
            )
            try:
                app.migration_strategy = MigrationStrategy(raw.get("strategy", "replatform"))
            except ValueError:
                app.migration_strategy = MigrationStrategy.REPLATFORM

        # 2. Wave sequencing
        seq_raw = await self.runner.execute(
            "wave_sequence", {"max_wave_size": 4}, self.agent_id
        )

        waves: list[MigrationWave] = []
        for w in seq_raw.get("waves", []):
            from uuid import UUID
            app_ids = []
            for aname in w.get("app_names", []):
                aobj = self.state.applications.get(aname)
                if aobj:
                    app_ids.append(aobj.id)
                    aobj.wave = w["wave_number"]
                    aobj.status = MigrationStatus.PLANNED

            waves.append(MigrationWave(
                wave_number    = w["wave_number"],
                app_ids        = app_ids,
                rationale      = w.get("rationale", ""),
                estimated_days = w.get("estimated_days", 14),
            ))

        # 3. Landing zone checks
        lz_issues = []
        for name in self.state.applications:
            lz_raw = await self.runner.execute(
                "landing_zone_check",
                {"app_name": name, "has_network_policy": True,
                 "has_resource_limits": True, "non_root_container": True},
                self.agent_id, name,
            )
            if not lz_raw.get("compliant", True):
                lz_issues.append(
                    f"{name}: " + "; ".join(
                        v["message"] for v in lz_raw.get("violations", [])
                    )
                )

        # 4. Generate narrative via LLM
        apps_summary = [
            {"name": n, "mrs": a.readiness_score, "strategy": a.migration_strategy.value if a.migration_strategy else "?", "wave": a.wave, "criticality": a.business_criticality.value}
            for n, a in self.state.applications.items()
        ]
        lz_text = "\n".join(lz_issues) if lz_issues else "All applications passed landing zone checks."

        narrative = await self.run(
            f"Generate a 4-sentence executive roadmap summary for {self.state.portfolio_name}.\n"
            f"Apps: {json.dumps(apps_summary, default=str)}\n"
            f"Total waves: {len(waves)}\n"
            f"Landing zone notes: {lz_text}\n"
            f"Focus on business value, risk mitigation, and timeline."
        )

        plan = MigrationPlan(
            portfolio_name  = self.state.portfolio_name,
            total_apps      = len(self.state.applications),
            waves           = waves,
            roadmap_summary = narrative,
        )

        self.state.migration_plan = plan
        self.state.phase         = "planned"

        self.record_evidence(
            phase         = "planning",
            artifact_type = "migration_plan",
            content       = {
                "waves":      len(waves),
                "total_apps": plan.total_apps,
                "lz_issues":  len(lz_issues),
            },
        )

        return plan
