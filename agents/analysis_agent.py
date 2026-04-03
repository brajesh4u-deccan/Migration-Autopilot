"""Analysis Agent — SAST, SBOM, CVE, MRS scoring, dependency graph"""

from __future__ import annotations

from agents.base_agent import BaseAgent
from models.schema import (
    AnalysisResult, Application, MigrationStatus,
    SecurityFinding, Severity, Vulnerability,
)


class AnalysisAgent(BaseAgent):

    agent_id = "analysis-agent"

    system_prompt = """
You are the Analysis Agent for Migration Autopilot.

YOUR RESPONSIBILITIES:
- For each application:
  1. Run SAST scan with sast_scan.
  2. Generate SBOM with sbom_generate.
  3. Look up CVEs with cve_lookup.
  4. Compute the Migration Readiness Score with mrs_compute.
- After all tools complete, output a JSON with key "analysis_results" listing
  each app name, mrs_score, critical_cve_count, high_cve_count, sast_finding_count,
  and recommended_strategy_hint ("rehost"|"replatform"|"refactor"|"retire").

RULES:
- Never fabricate CVE IDs — only report what cve_lookup returns.
- mrs_compute must be called with sub-scores derived from the tool results.
- Ground every recommendation in tool output evidence.
"""

    async def analyse_app(self, app: Application) -> AnalysisResult:
        """Run full analysis pipeline for one application."""
        name = app.name

        # ── SAST ──────────────────────────────────────────────────────
        sast_raw = await self.runner.execute(
            "sast_scan", {"app_name": name}, self.agent_id, name
        )
        sast_findings = [
            SecurityFinding(**f) for f in sast_raw.get("findings", [])
        ]

        # ── SBOM ──────────────────────────────────────────────────────
        sbom_raw = await self.runner.execute(
            "sbom_generate", {"app_name": name}, self.agent_id, name
        )

        # ── CVE ───────────────────────────────────────────────────────
        cve_raw = await self.runner.execute(
            "cve_lookup", {"app_name": name}, self.agent_id, name
        )
        vulns = [Vulnerability(**v) for v in cve_raw.get("vulnerabilities", [])]

        critical_count = cve_raw.get("critical_count", 0)
        high_count     = cve_raw.get("high_count", 0)

        # ── Derive sub-scores for MRS ─────────────────────────────────
        sast_penalty   = min(len(sast_findings) * 8, 60)
        sec_score      = max(100 - (critical_count * 25) - (high_count * 10) - sast_penalty, 5)
        has_docker     = 1
        container_s    = 70.0 if not has_docker else 50.0   # simulate
        dep_s          = 80.0 if len(app.dependencies) < 5 else 65.0

        mrs_raw = await self.runner.execute(
            "mrs_compute",
            {
                "app_name":                name,
                "security_score":          float(sec_score),
                "dependency_clarity_score": dep_s,
                "containerization_score":  container_s,
            },
            self.agent_id,
            name,
        )

        mrs     = mrs_raw.get("mrs", 50.0)
        label   = mrs_raw.get("label", "")
        breakdown = mrs_raw.get("breakdown", {})

        result = AnalysisResult(
            application_id        = app.id,
            vulnerabilities       = vulns,
            security_findings     = sast_findings,
            readiness_score       = mrs,
            readiness_breakdown   = breakdown,
            recommendations       = [label],
        )

        # Update application state
        app.readiness_score = mrs
        app.status          = MigrationStatus.ANALYZED
        self.state.analysis_results[name] = result

        self.record_evidence(
            phase         = "analysis",
            artifact_type = "analysis_result",
            content       = {
                "app": name, "mrs": mrs,
                "cves": len(vulns),
                "sast_findings": len(sast_findings),
            },
            app_name = name,
        )

        return result

    async def analyse_portfolio(self) -> dict[str, AnalysisResult]:
        """Analyse every discovered application in the portfolio."""
        results: dict[str, AnalysisResult] = {}
        for name, app in self.state.applications.items():
            results[name] = await self.analyse_app(app)

        # Build dependency graph
        await self.runner.execute(
            "dependency_graph", {}, self.agent_id
        )

        self.state.phase = "analyzed"
        return results
