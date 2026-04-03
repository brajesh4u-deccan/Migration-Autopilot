
Here are the steps to use Migration Autopilot to discover your on-premises environment:

Prerequisites
Python 3.10+ installed on your machine
An LLM API key (OpenAI or Azure OpenAI) — or use --offline mode for a demo without one
Clone or navigate to the migration_autopilot workspace
**Step 1 — Install Dependencies**

" ```python
cd /Users/Rajesh80/migration_autopilot
pip install -r requirements.txt"

```
**Step 2 — Launch the Platform
**
You have several run modes:

Command	Description
python main.py	Interactive wizard — prompts for API key, provider, model, and portfolio
python [main.py](http://_vscodecontentref_/1) --demo	Uses the built-in 6-app demo portfolio
python [main.py](http://_vscodecontentref_/2) --demo --auto	Demo portfolio + auto-approves all human gates
python [main.py](http://_vscodecontentref_/3) --demo --offline	Full demo with no API key required (template LLM responses + simulated tools)
python [main.py](http://_vscodecontentref_/4) --config-only	Only runs the setup wizard, then exits
For a quick first run (no API key needed):
" python main.py --demo --offline --auto"

**Step 3 — Configuration Wizard**
When you run main.py, the interactive wizard walks you through:

Choose LLM Provider — OpenAI (1), Azure OpenAI (2), or Other (3)
Enter API Key — input is hidden; saved to .env
Azure settings (only if Azure OpenAI selected) — endpoint URL, deployment name, API version
Choose Model — e.g. gpt-4o (recommended), gpt-4o-mini, gpt-4-turbo, etc.
Portfolio name — a label for your portfolio (default: "Enterprise Portfolio")
Dry-run mode — Yes simulates all tool calls (no real Git/K8s/APM access needed); No for live environment

**Step 4 — Enter Your On-Prem Application Portfolio**
If you did not use --demo, the wizard prompts you to enter each application:
```python

App 1
  Name (or 'done'/'demo'): payments-api
  Git repo URL:             https://github.com/acme/payments-api
  Criticality:              P1          # P1 (highest), P2, P3
  Team owner:               payments-team
  ✓ Added: payments-api

App 2
  Name (or 'done'/'demo'): auth-service
  ...

  Name (or 'done'/'demo'): done
```

Type done when finished, or demo to switch to the built-in 6-app portfolio.

**Step 5 — Discovery Phase Executes
**

Once you confirm the run, the Discovery Agent kicks off and runs four discovery tools in sequence:

Tool	What It Discovers
git_crawl	Scans each Git repo — detects languages, frameworks, build tools, DB engines, messaging (Kafka, etc.), LoC, Dockerfile presence, CI pipeline existence
cloud_inventory	Queries cloud provider APIs — VMs, SQL databases, storage accounts, SKUs, regions, monthly costs
k8s_inventory	Queries Kubernetes cluster — namespaces, deployments, replica counts, container images, services, CRDs
apm_service_map	Fetches runtime dependency maps from APM/OpenTelemetry — source→target service calls, protocols, avg RPS, p99 latency
In dry-run mode, these tools return realistic simulated data. In live mode, they connect to your actual Git repos, cloud subscriptions, K8s clusters, and APM endpoints.

Step 6 — Review Discovery Results
After discovery completes, you'll see a summary like:

─# ─── PHASE 1: DISCOVERY ────
  → Discovering 6 applications…
  ✓ 6 applications discovered

⏸  HUMAN APPROVAL REQUIRED — DISCOVERY REVIEW
  <summary of discovered apps, tech stacks, dependencies>
  Approve? (yes/no):


At this approval gate you can review what was found before proceeding. Type yes to advance to the Analysis phase or no to halt.

Step 7 — Check Outputs
Discovery results are persisted to the reports directory:

Evidence files — per-app JSON: reports/evidence_payments-api_*.json, etc.
Audit log — reports/audit_log_*.json — every tool call with timestamps
Portfolio summary — reports/portfolio_summary_*.json — aggregated discovery data
Summary of Discovery Data Collected
For each on-prem application, discovery captures:

Data Point	Source
Languages & frameworks	git_crawl (static analysis)
Build tool (Maven, npm, pip…)	git_crawl
Database engines	git_crawl + apm_service_map
Messaging systems	git_crawl
Lines of code	git_crawl
Dockerfile / CI pipeline existence	git_crawl
Infrastructure (VMs, DBs, storage)	cloud_inventory
Kubernetes workloads & images	k8s_inventory
Runtime service dependencies (RPS, latency)	apm_service_map
Monthly infrastructure cost	cloud_inventory

After discovery, the workflow continues automatically through Analysis → Planning → Refactoring → Validation, each with its own approval gate — but you can stop at discovery by rejecting the gate.