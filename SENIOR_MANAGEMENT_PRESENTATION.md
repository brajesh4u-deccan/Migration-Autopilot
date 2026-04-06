# Migration Autopilot — Senior Management Briefing
**Agentic AI Platform for Application & Infrastructure Modernisation**
*Presentation Points | April 2026*

---

## Slide 1 — The Problem We Are Solving

- Enterprise portfolios carry **100–1,000+ applications** spread across legacy VMs, bare-metal servers, containers, and cloud services
- Traditional migration programs rely on **manual discovery workshops** and point-in-time spreadsheets — these go stale within weeks
- Hidden runtime dependencies cause **unexpected outages** when apps are moved without full coupling maps
- Migration programs routinely **exceed budget and timelines** due to incomplete analysis, inconsistent refactoring quality, and no automated validation
- There is **no single audit trail** connecting an AI recommendation to the evidence behind it — creating regulatory and governance risk

---

## Slide 2 — What Is Migration Autopilot?

> **Migration Autopilot** is an enterprise-grade, AI-powered automation platform that continuously discovers, analyses, plans, refactors, validates, and orchestrates the migration of applications and infrastructure — always grounded in evidence, always under human governance.

**One-line positioning:**  
*"From spreadsheet to cloud-native — automated, auditable, and risk-aware."*

---

## Slide 3 — Business Value at a Glance

| Business Metric | Manual Approach | Migration Autopilot |
|---|---|---|
| Discovery time per application | 2–4 weeks | Hours (automated) |
| Dependency mapping accuracy | ~60% (manual) | 90%+ (live telemetry + code analysis) |
| Security scan coverage | Spot checks | 100% automated SAST + CVE scan |
| Migration wave planning | Manual spreadsheets | AI-generated, risk-ranked wave plans |
| Refactoring consistency | Team-dependent | Policy-enforced, templated artifacts |
| Audit & compliance evidence | Manually compiled | Auto-generated evidence packs per app |

**Key Business Outcomes:**
- Reduce migration program duration by **40–60%**
- Eliminate manual discovery effort — redirect skilled engineers to high-value work
- Reduce post-migration production incidents through automated validation gates
- Generate compliance-ready audit trails for every change recommended by AI

---

## Slide 4 — How It Works: The 6-Phase Workflow

```
DISCOVERY → ANALYSIS → PLANNING → REFACTORING → VALIDATION → DEPLOYMENT
```

1. **Discovery** — Ingests Git repositories, cloud inventory, Kubernetes clusters, VMware vCenter, APM telemetry, and CSV/Excel imports. Builds live inventory of every application and infrastructure resource.

2. **Analysis** — Runs automated SAST scans, generates SBOMs (Software Bill of Materials), scores CVE exposure, and computes a **Migration Readiness Score (MRS)** per application.

3. **Planning** — AI recommends a **6R strategy** (Rehost, Replatform, Refactor, Repurchase, Retire, Retain) per app. Produces risk-ranked **wave plans** aligned to business criticality.

4. **Refactoring** — Auto-generates secure Dockerfiles, Kubernetes manifests, and CI/CD pipelines per application. All changes are staged as **Pull Requests**, never committed directly.

5. **Validation** — Runs policy checks against landing zone rules, generates **test evidence packs**, and blocks migration if critical violations are found.

6. **Deployment** — Orchestrated wave-by-wave execution with rollback readiness at every step.

---

## Slide 5 — Multi-Agent Architecture

The platform deploys a **fleet of 6 specialised AI agents**, each with a defined scope and tool boundary:

| Agent | Responsibility |
|---|---|
| **Master Orchestrator** | Drives the workflow state machine; enforces approval gates; retries on failure |
| **Discovery Agent** | Integrates with vCenter, Git, K8s, APM, and cloud APIs to build the asset inventory |
| **Analysis Agent** | Runs SAST, SBOM generation, CVE lookup, and Migration Readiness Scoring |
| **Planning Agent** | Recommends 6R strategies; generates wave sequencing and roadmap narratives |
| **Refactoring Agent** | Generates Dockerfiles, K8s manifests, CI/CD pipelines via registered tools |
| **Validation Agent** | Executes policy checks and produces test evidence packs with pass/fail verdicts |

**Critical Design Principle:** No agent executes arbitrary commands. All actions go through a **Gated Tool Runner** — every tool call is logged, authorisation-checked, and audited before execution.

---

## Slide 6 — Governance, Security & Human Oversight

- **Human-in-the-Loop Approval Gates** at every phase transition — no phase advances without explicit human sign-off
- **Full Audit Log** — every AI tool call, input, output, and decision is persisted with a unique trace ID and timestamp
- **Evidence-Grounded Recommendations** — the platform never guesses; every recommendation cites the scan result, graph fact, or telemetry data that supports it
- **Gated Tool Runner** — the only mechanism through which agents interact with external systems; agents cannot execute shell commands or make arbitrary API calls
- **Secrets never appear in AI context** — credentials are stripped before any data is passed to the LLM
- **SAST + CVE scanning built-in** — security is not a post-migration check; it is enforced at the analysis and validation stages
- **Policy gates enforce enterprise landing zone rules** — LZ compliance is validated before any artifact is approved

---

## Slide 7 — Tangible Outputs Produced

The platform produces ready-to-use, auditable artefacts for every application:

- **Dependency Graph** — visual and queryable map of all service-to-service couplings
- **Migration Readiness Score (MRS)** — 0–100 score per application with sub-component breakdown
- **Wave Plan / Roadmap** — prioritised migration sequence with rationale and estimated timelines
- **Secure Dockerfiles** — multi-stage, non-root, base-image-pinned container definitions
- **Kubernetes Manifests** — Deployment, Service, HPA, NetworkPolicy with resource limits
- **CI/CD Pipeline Updates** — includes image CVE scanning and policy checks
- **Test Evidence Packs** — per-application test results and policy check verdicts
- **Audit Log** — immutable record of every agent action, approval, and artefact generated

---

## Slide 8 — Supported Environments & Integrations

| Category | Integrations |
|---|---|
| Source Control | GitHub, Azure DevOps, GitLab |
| On-Premises | VMware vCenter (pyVmomi), SSH guest OS fingerprinting, network topology mapping |
| Cloud | Azure (subscription inventory, Azure Migrate), AWS, GCP |
| Containers | Kubernetes API, Helm |
| Observability | OpenTelemetry / APM service maps |
| Security | SAST tools, SBOM generators, CVE databases |
| Data Import | Excel / CSV portfolio upload (fallback when vCenter unavailable) |
| AI Models | OpenAI (GPT-4o), Azure OpenAI — configurable per deployment |

---

## Slide 9 — What Makes This Different

1. **Evidence-first, not guess-first** — every decision traces back to a real data source (scan, telemetry, code)
2. **Not a one-time assessment tool** — the discovery runs continuously; the inventory stays current
3. **Enterprise governance baked in** — approval gates, audit logs, and policy checks are not add-ons; they are core to the architecture
4. **Scales to 1,000+ applications** — parallel agent execution with configurable concurrency limits
5. **Hybrid environment support** — covers on-prem VMware estates as well as cloud-native workloads in a single inventory
6. **LLM-agnostic** — can run on OpenAI or Azure OpenAI; low temperature settings ensure deterministic, reproducible agent outputs
7. **Dry-run mode** — full simulation capability allows the platform to be demonstrated and tested without real API credentials

---

## Slide 9b — VM Migration: On-Premises to Cloud

### The On-Premises VM Challenge

- Many enterprises run hundreds of VMs on **VMware vCenter** across multiple datacenters — inventory is incomplete, dependencies are undocumented, and guest OS versions are unknown
- Manual VM assessments require teams of engineers with infrastructure access, taking weeks per site
- Moving VMs without dependency maps risks **network partition, application failure, and data loss**

---

### How Migration Autopilot Handles VM Discovery

The Discovery Agent connects directly to **VMware vCenter via the vSphere API (pyVmomi)** and captures a complete inventory automatically:

| Data Captured | Source |
|---|---|
| VM name, CPU, RAM, disk sizes | vCenter vSphere API |
| IP addresses, NIC and port-group assignment | vCenter + guest tools |
| ESXi host, cluster, datacenter, datastore | vCenter |
| Power state (on/off/suspended) | vCenter |
| Guest OS name and version | vCenter guest info + SSH |
| Installed packages (RPM/DEB/Windows registry) | SSH fingerprinting |
| Running services (`systemctl` / Windows Services) | SSH fingerprinting |
| Open TCP ports | SSH (`ss` / `netstat`) |
| Java and .NET runtime versions | SSH |
| Network topology — VLANs, DVS port groups, NSX segments | vCenter DVS + NSX scan |

**No agent installed on VMs** — discovery uses read-only vCenter API + optional SSH access only.

---

### Fallback: No vCenter Access?

When vCenter is behind a firewall or unavailable, the platform accepts an **Excel or CSV file import** (e.g. RVTools export):

| Required Column | Example Value |
|---|---|
| VM Name | `erp-app-01` |
| IP Address | `10.10.2.15` |
| Guest OS | `Red Hat Enterprise Linux 9` |
| CPU Count | `8` |
| Memory (GB) | `32` |
| Disk (GB) | `500` |
| Power State | `poweredOn` |
| Criticality | `P1` |

> RVTools `.xlsx` exports and VMware Live Recovery exports import directly with no reformatting.

---

### VM Migration Methods Supported

Once VMs are discovered and assessed, Migration Autopilot supports **three migration execution paths**:

| Method | Use Case | Downtime |
|---|---|---|
| **Azure Migrate (Azure Site Recovery)** | Replicate and cut over VMs to Azure IaaS | Minimal (planned cutover window) |
| **VMware HCX** | Live migration to Azure VMware Solution (AVS) with network extension | Near-zero (vMotion-based) |
| **vMotion (intra-vCenter)** | Move VMs between ESXi hosts within the same vCenter | Zero downtime |

Each method supports three actions:

- **Replicate** — start continuous disk replication to the target
- **Status** — check replication progress (0–100%) in real time
- **Cutover** — trigger final cutover (shuts down source VM, promotes replica)

---

### VM Migration Readiness Scoring

Every discovered VM receives a **Migration Readiness Score (MRS 0–100)** based on:

| Factor | Weight |
|---|---|
| OS supportability on target platform | High |
| End-of-life OS or runtime (Java, .NET) versions | High |
| CVE exposure (Critical/High vulnerabilities) | High |
| Open port attack surface | Medium |
| Undocumented dependencies (no network map) | Medium |
| Complexity of installed software stack | Low |

**Score-to-strategy mapping:**

| MRS Range | Recommended Strategy |
|---|---|
| 75–100 | Rehost (lift-and-shift) — Wave 1 |
| 50–74 | Replatform — container or PaaS target — Wave 2 |
| 35–49 | Refactor — re-architect before migration — Wave 3 |
| < 35 | Retire or Replace |

---

### Network Topology Mapping for VMs

Before any VM moves, Migration Autopilot maps every network segment to identify:

- **VLAN assignments** and DVS port-group connections
- **NSX micro-segmentation** rules in place
- **Inter-VM communication** paths — which VMs talk to which
- **Gateway and subnet** topology per segment

This map drives **wave sequencing** — tightly coupled VMs are migrated together in the same wave to avoid network breakage.

Example topology discovered in a real environment:

| Segment | VLAN | Type | Connected VMs |
|---|---|---|---|
| PROD-VLAN-101 | 101 | Distributed | payments-svc-01, auth-svc-01 |
| PROD-VLAN-102 | 102 | Distributed | erp-app-01, erp-db-01 |
| DEV-VLAN-200 | 200 | Standard | notification-svc-01, reporting-worker-01 |
| NSX-Segment-DMZ | — | NSX Segment | (isolated) |

---

### VM Migration Governance Controls

- **Human approval gate after discovery** — no VM is assessed or moved without explicit sign-off on the inventory
- **Azure Site Recovery REST API** used for replication — no proprietary agents beyond the standard ASR mobility service
- **Credentials never stored in AI context** — vCenter password, SSH key, and Azure credentials are environment-variable injected and never passed to the LLM
- **Audit log** records every replication start, status check, and cutover with timestamps and actor identity
- **Dry-run mode** simulates a full vCenter inventory and wave plan with no live connections — safe for pre-sales and planning workshops

---

## Slide 10 — Current State & Roadmap

### What Is Built Today (v1.0)
- Full 6-phase workflow operational end-to-end
- All 6 agents implemented with tool-calling via the Gated Tool Runner
- vCenter, Git, K8s, APM, and file-import discovery channels active
- Audit log and evidence pack generation per application
- Interactive terminal UI with approval gates
- Demo mode — runs without live credentials for evaluation

### Near-Term Roadmap (Q2–Q3 2026)
- Integration with Azure Migrate for live deployment orchestration
- Graph database integration for persistent dependency maps
- Web-based dashboard for portfolio status and wave plan visualisation
- Role-based access control for multi-team environments
- Extended CI/CD integrations (GitHub Actions, Azure Pipelines, GitLab CI)

### Strategic Direction (H2 2026 and beyond)
- Continuous monitoring post-migration (drift detection)
- FinOps integration — rightsizing recommendations and TCO tracking
- Multi-cloud landing zone templates
- Expansion to 15+ discovery connectors

---

## Slide 11 — Recommended Next Steps for Management

1. **Approve a Pilot** — select 10–20 applications from the portfolio to run through Migration Autopilot in dry-run mode; review outputs with no production impact
2. **Assign a Platform Owner** — designate an Enterprise Architect or Platform Engineer to own the control plane and toolchain integrations
3. **Define Approval Personas** — identify who holds approval authority at each workflow gate (Architect, Security Officer, PMO)
4. **Connect to Live Sources** — provide read-only access to vCenter, Git, and cloud subscriptions for the first live discovery run
5. **Review Evidence Packs** — validate that the MRS scores and wave plan align with known portfolio priorities before enabling automated refactoring

---

## Summary

> **Migration Autopilot turns a multi-year, manually-intensive migration programme into a continuously-running, AI-driven modernisation engine — with full governance, security, and human oversight at every step.**

- Faster discovery. Smarter planning. Consistent refactoring. Auditable evidence.
- Built for large enterprise portfolios. Deployed on Kubernetes. Governed end-to-end.

---

*Prepared by: Technical Architecture Team | April 2026*
*Platform: Migration Autopilot v1.0 | Repository: brajesh4u-deccan/Migration-Autopilot*
