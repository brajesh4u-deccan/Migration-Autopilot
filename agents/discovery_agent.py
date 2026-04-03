"""Discovery Agent — Git, cloud inventory, K8s, APM, vCenter on-prem ingestion"""

from __future__ import annotations

import json
from typing import Any

from agents.base_agent import BaseAgent
from models.schema import (
    Application, BusinessCriticality, InfraResource, MigrationStatus,
    ServiceDependency, TechStack, VCenterInventory, VMwareVM,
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
- Discover on-premises VMware VMs using the vcenter_inventory tool.
- Fingerprint guest OS on VMs using the guest_os_discovery tool.
- Map on-prem networks using the network_topology tool.
- Import VM inventory from Excel/CSV using the file_import tool (when vCenter is unavailable).
- After calling the available tools, synthesise a structured summary of
  discovered applications, their tech stacks, and infrastructure resources.

RULES:
- For on-prem/vCenter mode call tools in this order:
    vcenter_inventory → guest_os_discovery (per VM) → network_topology.
  OR if vCenter is unavailable: file_import → guest_os_discovery (per VM with IPs).
- For cloud/app mode call tools: git_crawl → cloud_inventory → k8s_inventory → apm_service_map.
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

    # ------------------------------------------------------------------
    # vCenter / On-Premises VM Discovery
    # ------------------------------------------------------------------

    async def discover_vcenter_portfolio(
        self,
        vcenter_params:  dict[str, Any],
        ssh_params:      dict[str, Any] | None = None,
        import_file:     str | None = None,
    ) -> list[Application]:
        """
        Discover on-premises VMs via vCenter (or file-import fallback),
        then SSH-fingerprint each powered-on VM.

        Steps:
          1. vcenter_inventory  — enumerate all VMs, hosts, datastores, nets
             OR file_import     — if vcenter_params is empty and import_file given
          2. network_topology   — VLAN / NSX segment map
          3. guest_os_discovery — SSH into each powered-on VM (if ssh_params set)

        Returns: list of Application objects (one per VM).
        """

        # ── Step 1: Inventory (vCenter live or file import) ───────────────────
        if import_file:
            raw_inventory = await self.runner.execute(
                tool_name = "file_import",
                params    = {"file_path": import_file},
                agent_id  = self.agent_id,
            )
        else:
            raw_inventory = await self.runner.execute(
                tool_name = "vcenter_inventory",
                params    = vcenter_params,
                agent_id  = self.agent_id,
            )

        vms_raw: list[dict[str, Any]] = raw_inventory.get("vms", [])

        # ── Step 2: Network topology ──────────────────────────────────────────
        if vcenter_params and not import_file:
            await self.runner.execute(
                tool_name = "network_topology",
                params    = vcenter_params,
                agent_id  = self.agent_id,
            )

        # ── Step 3: Guest OS fingerprinting ───────────────────────────────────
        guest_info: dict[str, dict[str, Any]] = {}
        if ssh_params:
            for vm in vms_raw:
                # Only probe powered-on VMs that have an IP
                if vm.get("power_state") != "poweredOn":
                    continue
                ips = vm.get("ip_addresses", [])
                if not ips:
                    continue
                probe_params = {
                    "vm_name":   vm["name"],
                    "ip_address": ips[0],
                    **ssh_params,
                }
                try:
                    g = await self.runner.execute(
                        tool_name = "guest_os_discovery",
                        params    = probe_params,
                        agent_id  = self.agent_id,
                        app_name  = vm["name"],
                    )
                    guest_info[vm["name"]] = g
                except Exception as exc:
                    # SSH failure on one VM must not abort the whole run
                    self.record_evidence(
                        phase         = "discovery",
                        artifact_type = "guest_ssh_error",
                        content       = {"vm": vm["name"], "error": str(exc)},
                    )

        # ── Build Application objects ─────────────────────────────────────────
        discovered: list[Application] = []

        for vm in vms_raw:
            name    = vm.get("name", f"vm-{len(discovered)}")
            guest   = guest_info.get(name, {})

            # Derive tech stack from guest OS info where available
            packages = guest.get("installed_packages", [])
            langs: list[str] = []
            frameworks: list[str] = []
            runtimes: list[str] = []

            if guest.get("java_versions"):
                langs.append("Java")
                runtimes.extend(guest["java_versions"][:2])
            if guest.get("dotnet_versions"):
                langs.append("C#")
                runtimes.extend(guest["dotnet_versions"][:2])
            if any("python" in p.lower() for p in packages):
                langs.append("Python")
            if any("node" in p.lower() for p in packages):
                langs.append("Node.js")
            if any("nginx" in p.lower() for p in packages):
                frameworks.append("nginx")
            if any("iis" in p.lower() for p in packages):
                frameworks.append("IIS")
            if any("tomcat" in p.lower() for p in packages):
                frameworks.append("Tomcat")

            # Map VM guest OS to OS label
            guest_os_full = vm.get("guest_os_full", "") or ""
            if langs:
                pass  # detected above
            elif "windows" in guest_os_full.lower():
                langs = ["Windows"]
            elif "linux" in guest_os_full.lower() or vm.get("guest_os", ""):
                langs = ["Linux"]

            # Infrastructure resource (the VM itself)
            infra = InfraResource(
                type        = "VirtualMachine",
                provider    = "on-prem",
                resource_id = vm.get("vm_id", name),
                sku         = f"{vm.get('cpu_count',0)}vCPU/{vm.get('memory_mb',0)//1024}GB",
                tags        = {
                    "cluster":    vm.get("cluster", ""),
                    "host":       vm.get("host_name", ""),
                    "datacenter": vm.get("datacenter", ""),
                    "datastore":  vm.get("datastore", ""),
                    "power":      vm.get("power_state", ""),
                    "source":     vm.get("source", "vcenter"),
                },
            )

            app = Application(
                name                 = name,
                description          = vm.get("annotation") or guest_os_full or None,
                tech_stack           = TechStack(
                    languages   = langs or ["Unknown"],
                    frameworks  = frameworks,
                    runtime     = ", ".join(runtimes) if runtimes else None,
                    db_engines  = [p for p in packages if any(
                        db in p.lower() for db in ["sql","postgres","mysql","oracle","mongo"]
                    )][:3],
                ),
                infra_resources      = [infra],
                dependencies         = [],
                business_criticality = BusinessCriticality.P2,
                team_owner           = "platform-team",
                status               = MigrationStatus.DISCOVERED,
            )
            self.state.applications[name] = app
            discovered.append(app)

        # Record evidence
        self.record_evidence(
            phase         = "discovery",
            artifact_type = "vcenter_discovered_vms",
            content       = {
                "count":  len(discovered),
                "names":  [a.name for a in discovered],
                "source": "file_import" if import_file else "vcenter",
            },
        )

        self.state.phase = "discovered"
        return discovered
