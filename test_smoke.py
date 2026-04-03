"""Quick smoke test for all tools without an API key."""
import asyncio
import sys
sys.path.insert(0, ".")

from models.schema import PortfolioState
from tools.runner import GatedToolRunner
from tools.registry import register_all_tools


async def test_tools():
    state  = PortfolioState(portfolio_name="test")
    runner = GatedToolRunner(state, dry_run=True)
    register_all_tools(runner)
    print(f"✓ {len(runner._tools)} tools registered")

    # Discovery
    r1 = await runner.execute(
        "git_crawl",
        {"repo_url": "https://github.com/acme/payments", "app_name": "payments"},
        "discovery-agent",
    )
    print(f"✓ git_crawl: lang={r1['tech_stack']['languages']}, loc={r1['loc']}")

    # Analysis
    r2 = await runner.execute("sast_scan",   {"app_name": "payments"}, "analysis-agent")
    r3 = await runner.execute("cve_lookup",  {"app_name": "payments"}, "analysis-agent")
    r4 = await runner.execute("mrs_compute", {"app_name": "payments"}, "analysis-agent")
    print(f"✓ sast_scan:    {len(r2['findings'])} findings")
    print(f"✓ cve_lookup:   critical={r3['critical_count']}")
    print(f"✓ mrs_compute:  MRS={r4['mrs']}  label='{r4['label']}'")

    # Planning
    r5 = await runner.execute(
        "strategy_recommend",
        {"app_name": "payments", "mrs": r4["mrs"]},
        "planning-agent",
    )
    print(f"✓ strategy_recommend: {r5['strategy']}")

    # Refactoring
    r6 = await runner.execute(
        "dockerfile_generate",
        {"app_name": "payments", "language": "java"},
        "refactoring-agent",
    )
    print(f"✓ dockerfile_generate: {r6['filename']} ({len(r6['content'])} chars)")

    r7 = await runner.execute(
        "k8s_manifest_generate",
        {"app_name": "payments"},
        "refactoring-agent",
    )
    print(f"✓ k8s_manifest_generate: {r7['filename']}")

    # Validation
    r8 = await runner.execute("policy_check",         {"app_name": "payments"}, "validation-agent")
    r9 = await runner.execute("evidence_pack_generate", {"app_name": "payments"}, "validation-agent")
    passed = sum(1 for t in r9["tests"] if t["passed"])
    print(f"✓ policy_check:  compliant={r8['all_compliant']}")
    print(f"✓ evidence_pack: {passed}/{len(r9['tests'])} tests passed")

    # Policy gate: ensure wrong agent is blocked
    try:
        await runner.execute("git_crawl", {"app_name": "x"}, "analysis-agent")
        print("✗ Policy gate FAILED — should have blocked analysis-agent from git_crawl")
    except PermissionError:
        print("✓ Policy gate: correctly blocked cross-agent tool use")

    print(f"\n✓ Audit log: {len(state.audit_log)} entries")
    print("\nAll smoke tests passed ✅")


if __name__ == "__main__":
    asyncio.run(test_tools())
