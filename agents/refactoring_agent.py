"""Refactoring Agent — Dockerfile, K8s manifests, CI/CD pipeline generation"""

from __future__ import annotations

from agents.base_agent import BaseAgent
from models.schema import (
    Application, MigrationStatus, RefactoringArtifact, RefactoringResult,
)


class RefactoringAgent(BaseAgent):

    agent_id = "refactoring-agent"

    system_prompt = """
You are the Refactoring Agent for Migration Autopilot.

YOUR RESPONSIBILITIES:
- Generate secure containerisation artifacts for each application:
  1. Dockerfile  — use dockerfile_generate tool.
  2. Kubernetes manifests (Deployment, Service, HPA, NetworkPolicy)
     — use k8s_manifest_generate tool.
  3. CI/CD pipeline — use cicd_pipeline_update tool.

RULES:
- ALL artifacts must be generated via registered tools — never hand-craft raw YAML/Dockerfile.
- Dockerfiles must be multi-stage, use non-root users, and pin base image versions.
- Kubernetes manifests must include resource limits and NetworkPolicy (LZ-RES-002, LZ-NET-001).
- CI/CD pipelines must include image CVE scanning and policy checks.
- Do NOT commit directly to main — all changes are staged as Pull Requests.
- Evidence: reference the language/framework from discovery in every tool call.
"""

    async def refactor_app(self, app: Application) -> RefactoringResult:
        """Generate all migration artifacts for one application."""
        name  = app.name
        lang  = "_".join(app.tech_stack.languages).lower() if app.tech_stack.languages else "java"
        # Normalise  e.g. "typescript" → "typescript", "c#" → "csharp"
        lang = lang.replace("c#", "csharp").replace("node.js", "typescript")

        artifacts: list[RefactoringArtifact] = []

        # 1. Dockerfile
        df_raw = await self.runner.execute(
            "dockerfile_generate",
            {
                "app_name":          name,
                "language":          lang,
                "framework_version": "_".join(app.tech_stack.frameworks or []),
            },
            self.agent_id,
            name,
        )
        artifacts.append(RefactoringArtifact(
            artifact_type = "dockerfile",
            filename      = df_raw.get("filename", "Dockerfile"),
            content       = df_raw.get("content", ""),
            language      = lang,
        ))

        # 2. K8s manifests
        k8s_raw = await self.runner.execute(
            "k8s_manifest_generate",
            {
                "app_name":  name,
                "namespace": name.lower().replace("_", "-"),
                "image":     f"registry.example.com/{name.lower()}:latest",
                "port":      8080,
            },
            self.agent_id,
            name,
        )
        artifacts.append(RefactoringArtifact(
            artifact_type = "k8s_manifest",
            filename      = k8s_raw.get("filename", f"{name}-k8s.yaml"),
            content       = k8s_raw.get("content", ""),
        ))

        # 3. CI/CD pipeline
        cicd_raw = await self.runner.execute(
            "cicd_pipeline_update",
            {"app_name": name, "registry": "ghcr.io/acme"},
            self.agent_id,
            name,
        )
        artifacts.append(RefactoringArtifact(
            artifact_type = "cicd_pipeline",
            filename      = cicd_raw.get("filename", ".github/workflows/ci.yml"),
            content       = cicd_raw.get("content", ""),
        ))

        # Use LLM to write a PR description grounded in artifacts
        pr_desc = await self.run(
            f"Write a concise (150-word) Pull Request description for containerising "
            f"{name}. Language: {lang}. "
            f"Framework: {', '.join(app.tech_stack.frameworks or [])}. "
            f"Artifacts generated: Dockerfile, K8s manifests, GitHub Actions pipeline. "
            f"Reference evidence: MRS={app.readiness_score}, strategy={app.migration_strategy}.",
            app_name = name,
        )

        result = RefactoringResult(
            application_id = app.id,
            artifacts      = artifacts,
            pr_description = pr_desc,
        )

        app.status = MigrationStatus.REFACTORING
        self.state.refactoring_results[name] = result

        self.record_evidence(
            phase         = "refactoring",
            artifact_type = "refactoring_result",
            content       = {
                "app": name,
                "artifacts": [a.artifact_type for a in artifacts],
            },
            app_name = name,
        )

        return result

    async def refactor_wave(self, wave_number: int) -> dict[str, RefactoringResult]:
        """Refactor all apps assigned to a specific wave."""
        results: dict[str, RefactoringResult] = {}
        for name, app in self.state.applications.items():
            if app.wave == wave_number:
                results[name] = await self.refactor_app(app)
        return results
