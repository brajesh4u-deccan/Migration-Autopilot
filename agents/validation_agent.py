"""Validation Agent — policy checks, evidence pack generation, test results"""

from __future__ import annotations

from agents.base_agent import BaseAgent
from models.schema import (
    Application, MigrationStatus, PolicyCheckResult,
    Severity, TestResult, ValidationResult,
)


class ValidationAgent(BaseAgent):

    agent_id = "validation-agent"

    system_prompt = """
You are the Validation Agent for Migration Autopilot.

YOUR RESPONSIBILITIES:
- Validate all generated artifacts for each application:
  1. Run policy checks with policy_check to ensure LZ compliance.
  2. Generate a test evidence pack with evidence_pack_generate.
  3. Determine the overall pass/fail outcome.
- Return a JSON with: app_name, all_passed, pass_rate_pct, blocker_issues.

RULES:
- CRITICAL or HIGH policy violations are blockers — block migration if found.
- Evidence packs must reference tool output, not assumptions.
- Do NOT approve migration if any test failed AND it is tagged as critical.
- Always call both tools before making a determination.
"""

    async def validate_app(self, app: Application) -> ValidationResult:
        """Run validation pipeline for one application."""
        name = app.name

        # 1. Policy checks
        policy_raw = await self.runner.execute(
            "policy_check", {"app_name": name}, self.agent_id, name
        )
        policy_checks = [
            PolicyCheckResult(**c) for c in policy_raw.get("checks", [])
        ]

        # 2. Evidence / test pack
        evid_raw = await self.runner.execute(
            "evidence_pack_generate", {"app_name": name}, self.agent_id, name
        )
        test_results = [
            TestResult(**t) for t in evid_raw.get("tests", [])
        ]

        # Determine result
        policy_pass   = all(c.compliant for c in policy_checks)
        tests_pass    = evid_raw.get("all_tests_pass", False)
        all_pass      = policy_pass and tests_pass

        # Ask LLM to write validation summary
        summary = await self.run(
            f"Write a 2-sentence validation summary for {name}.\n"
            f"Policy checks passed: {policy_pass}. Tests passed: {tests_pass}.\n"
            f"Policy check details: {[c.model_dump() for c in policy_checks]}.\n"
            f"Test results: {[t.model_dump() for t in test_results]}.",
            app_name = name,
        )

        result = ValidationResult(
            application_id   = app.id,
            all_tests_passed = all_pass,
            test_results     = test_results,
            policy_checks    = policy_checks,
            image_scan_clean = tests_pass,
            evidence_summary = summary,
        )

        app.status = (
            MigrationStatus.VALIDATING if all_pass
            else MigrationStatus.FAILED
        )
        self.state.validation_results[name] = result

        self.record_evidence(
            phase         = "validation",
            artifact_type = "validation_result",
            content       = {
                "app":         name,
                "all_pass":    all_pass,
                "policy_pass": policy_pass,
                "tests_pass":  tests_pass,
            },
            app_name = name,
        )

        return result

    async def validate_wave(self, wave_number: int) -> dict[str, ValidationResult]:
        """Validate all apps in a wave that have been refactored."""
        results: dict[str, ValidationResult] = {}
        for name, app in self.state.applications.items():
            if app.wave == wave_number and name in self.state.refactoring_results:
                results[name] = await self.validate_app(app)
        return results
