"""Discovery Agent — Git, cloud inventory, K8s, APM ingestion"""

from __future__ import annotations

import json
from typing import Any

from agents.base_agent import BaseAgent
from models.schema import (
    Application, BusinessCriticality, MigrationStatus,
    ServiceDependency, TechStack,
)


class DiscoveryAgent(BaseAgent):

    agent_id = "discovery-agent"

    system_prompt = """
You are the Discovery Agent for Migration Autopilot.

YOUR RESPONSIBILITIES:
- Discover applications from Git repositories using the git_crawl tool.
- Discover cloud infrastructure using the cloud_inventory tool.
- Discover Kubernetes workloads using the k8s_inventory tool.
- Fetch runtime service maps using the apm_service_map tool.
- After calling the available tools, synthesise a structured summary of
  discovered applications, their tech stacks, and infrastructure resources.

RULES:
- Call tools in this order: git_crawl → cloud_inventory → k8s_inventory → apm_service_map.
- After all tool calls, return a JSON object with key "discovered_apps" (list).
- Each item must have: name, repo_url, tech_stack, dependencies, loc, dockerfile_exists.
- Do NOT guess missing fields — use null if unknown.
- NEVER include credentials or secrets in any response.
"""

    async def discover_portfolio(
        self,
        apps_input: list[dict[str, Any]],
        cloud_sub:  str = "demo-sub",
        k8s_url:    str = "https://k8s-demo",
        apm_url:    str = "https://otel-demo",
    ) -> list[Application]:
        """
        Discover all apps in the portfolio and populate PortfolioState.
        Returns list of Application objects.
        """

        prompt = (
            f"Discover the following {len(apps_input)} applications. "
            f"Cloud subscription: {cloud_sub}. K8s cluster: {k8s_url}. "
            f"APM endpoint: {apm_url}.\n\n"
            f"Applications to discover:\n"
            + json.dumps(apps_input, indent=2)
        )

        response_text = await self.run(prompt)
        discovered: list[Application] = []

        for app_input in apps_input:
            name     = app_input.get("name", f"app-{len(discovered)}")
            repo_url = app_input.get("repo_url", "")

            # Use tool directly to get structured data per app
            raw = await self.runner.execute(
                tool_name = "git_crawl",
                params    = {"repo_url": repo_url, "app_name": name},
                agent_id  = self.agent_id,
                app_name  = name,
            )

            tech = raw.get("tech_stack", {})
            deps = [
                ServiceDependency(**d)
                for d in raw.get("dependencies", [])
            ]

            app = Application(
                name                 = name,
                repo_url             = repo_url,
                tech_stack           = TechStack(**tech),
                dependencies         = deps,
                business_criticality = BusinessCriticality(
                    app_input.get("criticality", "P2")
                ),
                team_owner           = app_input.get("team", "platform-team"),
                status               = MigrationStatus.DISCOVERED,
            )
            self.state.applications[name] = app
            discovered.append(app)

        # Record evidence
        self.record_evidence(
            phase         = "discovery",
            artifact_type = "discovered_apps",
            content       = {"count": len(discovered), "names": [a.name for a in discovered]},
        )

        self.state.phase = "discovered"
        return discovered
