import json
from pathlib import Path

from naturals.accounts import Network
from naturals.ops.local_runner import LocalOperationRunner
from naturals.ops.taskstore import TaskStore
from salon_gap.engine import SalonGapEngine

ROOT = Path(__file__).resolve().parents[1]


def _setup(tmp_path):
    engine = SalonGapEngine(fixture_root=ROOT / "data" / "fixtures",
                            output_dir=tmp_path / "out")
    store = TaskStore(tmp_path / "state.db")
    net = Network.load(ROOT / "data" / "naturals_network.json")
    runner = LocalOperationRunner(engine, store, concurrency=4)
    return engine, store, net, runner


def test_local_runner_network_run(tmp_path):
    engine, store, net, runner = _setup(tmp_path)
    res = runner.run_network(net, only=["naturals-adyar", "naturals-peek",
                                        "naturals-gandhipuram"])
    run_id = res["run_id"]
    gov = res["governance"]
    assert gov["outlets_analysed"] == 3
    assert gov["health"]["average"] > 0

    # task stream: lifecycle events landed in the store
    tasks = store.recent_tasks(after_id=0)
    agents = {t["agent"] for t in tasks}
    assert "governance" in agents and "pipeline" in agents
    assert any(t["status"] == "done" for t in tasks)
    runs = store.runs()
    assert runs and runs[0]["run_id"] == run_id and runs[0]["status"] == "done"

    # reports written + indexed
    idx = {r["salon_id"] for r in store.report_index()}
    assert {"naturals-adyar", "naturals-peek"} <= idx
    assert (tmp_path / "out").glob("network_governance_*.json")
    gov_file = next((tmp_path / "out").glob("network_governance_*.json"))
    data = json.loads(gov_file.read_text())
    assert data["backend"] == "local" and data["run_id"] == run_id


def test_manual_summon_via_runner(tmp_path):
    engine, store, net, runner = _setup(tmp_path)
    res = runner.summon(net, "naturals-rspuram", "reputation",
                        triggered_by="mcp")
    assert res["run_id"].startswith("summon-")
    summons = store.summons(salon_id="naturals-rspuram")
    specs = {s["specialist"] for s in summons}
    assert "specialist.reputation" in specs, specs
    assert any(s["triggered_by"] == "mcp" for s in summons)
    # report now contains the specialist result
    reports = list((tmp_path / "out").glob("naturals-rspuram_*.json"))
    assert reports
    data = json.loads(reports[-1].read_text())
    assert "specialist.reputation" in data["agents"]
    assert any(s["agent"] == "specialist.reputation"
               for s in data["summon_log"])


def test_taskstore_thread_safety_smoke(tmp_path):
    import threading
    store = TaskStore(tmp_path / "t.db")
    run = store.create_run("outlet_run", "local", "t")

    def worker(i):
        for j in range(20):
            store.add_task(run, f"s{i}", "pipeline", "done", str(j))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(store.recent_tasks(after_id=0, limit=1000)) == 80


def test_adk_tools_offline(tmp_path):
    import os
    os.environ["NATURALS_OUT"] = str(tmp_path / "out")
    os.environ["NATURALS_DB"] = str(tmp_path / "s.db")
    # point the adk state at the real network/fixtures but temp output
    from naturals.adk_app import agents as A
    A._STATE.clear()
    try:
        outs = A.list_outlets()
        assert len(outs) == 10
        subs = A.list_sub_agents()
        assert len(subs) == 5
        gov = A.get_network_overview()
        assert "health" in gov and "automation_rules" in gov
        res = A.analyse_salon("naturals-peek")
        assert res["report"]["health_score"] < 60
        rcs = A.get_root_causes("naturals-peek")
        assert rcs and rcs[0]["chain"]
        ads = A.get_hyperlocal_ads("naturals-peek")
        assert "ad_readiness" in ads
        cards = A.competitor_battlecards("naturals-peek")
        assert cards
    finally:
        A._STATE.clear()
        for k in ("NATURALS_OUT", "NATURALS_DB"):
            os.environ.pop(k, None)


def test_mcp_server_registered_tools():
    from naturals.mcp_server import server
    # mcp v2: tools registered via @server.tool()
    manager = getattr(server, "_tool_manager", None)
    assert manager is not None
    names = set()
    for attr in ("_tools", "tools"):
        tools = getattr(manager, attr, None)
        if isinstance(tools, dict):
            names = set(tools)
            break
        if isinstance(tools, list):
            names = {getattr(t, "name", None) for t in tools}
            break
    assert "summon_sub_agent" in names
    assert "get_root_causes" in names
    assert "get_network_overview" in names


def test_adk_root_agent_graph():
    from naturals.adk_app import root_agent
    assert root_agent.name == "naturals_mother_governor"
    sub = [a.name for a in root_agent.sub_agents]
    assert sub == ["digital_audit_analyst", "discoverability_analyst",
                   "growth_strategist"]
    assert len(root_agent.tools) >= 10
