import pytest
from fastapi.testclient import TestClient

from quantmesh.agents.workflow import build_graph, route
from quantmesh.services.analysis import get_analysis, run_analysis
from quantmesh.services.steps import AnalysisRequest
from tests.conftest import make_pdf

STOCKS = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ITC.NS"]


def test_routing_logic():
    req = AnalysisRequest(enable_rag=False)
    assert route({"request": req, "done": []}) == "data_agent"
    assert route({"request": req, "done": ["data"]}) == "quant_agent"
    assert route({"request": req, "done": ["data", "quant"]}) == "portfolio_agent"
    assert route({"request": AnalysisRequest(enable_rag=True), "done": ["data", "quant"]}) == "rag_agent"
    assert route({"request": req, "done": ["data", "quant", "portfolio"]}) == "finish"
    assert route({"request": req, "done": [], "fatal_error": "x"}) == "finish"
    assert build_graph() is not None


def test_workflow_completes_and_skips_rag():
    r = run_analysis(AnalysisRequest(stocks=STOCKS, period_years=3))
    assert r["status"] == "completed", r["error"]
    logs = r["logs"].set_index("Agent")["Status"].to_dict()
    assert logs["Supervisor Agent"] == "Completed" and logs["Financial RAG Agent"] == "Skipped"
    assert logs["Data Intelligence Agent"] == logs["Quantitative Analysis Agent"] == logs["Portfolio Strategy Agent"] == "Completed"
    assert (r["logs"]["Duration_Seconds"] >= 0).all()
    p = r["portfolio"]
    assert p["recommended"] in p["allocations"]
    assert abs(p["allocations"][p["recommended"]]["Target_Weight"].sum() - 1) < 1e-6
    assert get_analysis(r["analysis_id"]) is r


def test_workflow_error_handling_for_invalid_input():
    r = run_analysis(AnalysisRequest(stocks=["TCS.NS", "INFY.NS"], max_allocation=30))
    assert r["status"] == "failed" and "impossible" in r["error"]
    assert r["logs"].iloc[0]["Status"] == "Failed" and r["portfolio"] is None


def test_workflow_with_rag_enabled_and_document():
    from quantmesh.rag.finsight import FinSight
    FinSight("wf_session").ingest(make_pdf(["Revenue from operations grew 9% to Rs 1,200 crore."]), "ar.pdf")
    r = run_analysis(AnalysisRequest(stocks=STOCKS, enable_rag=True, session_id="wf_session",
                                     rag_questions=["Has revenue increased?"]))
    assert r["status"] == "completed"
    assert r["logs"].set_index("Agent").loc["Financial RAG Agent", "Status"] == "Completed"
    assert "[p. 1]" in r["rag"]["answers"][0]["answer"]


@pytest.fixture(scope="module")
def client():
    from backend.main import app
    with TestClient(app) as c:
        yield c


def test_api_health_and_validation(client):
    assert client.get("/health").json()["status"] == "ok"
    assert len(client.get("/stocks").json()["universe"]) == 30
    assert client.post("/analysis/run", json={"risk_tolerance": 150}).status_code == 422
    assert client.post("/analysis/run", json={"period_years": 4}).status_code == 422
    assert client.post("/stocks/validate", json={"symbol": "^NSEI"}).json()["valid"] is False
    assert client.get("/analysis/not-an-id").status_code == 400
    assert client.post("/models/train").status_code == 403


def test_api_full_run_report_and_agents(client):
    r = client.post("/analysis/run", json={"stocks": STOCKS, "period_years": 3})
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "completed" and j["portfolio"]["recommended"]
    aid = j["analysis_id"]
    assert len(client.get(f"/agents/{aid}").json()["logs"]) == 5
    rep = client.get(f"/reports/{aid}")
    assert rep.status_code == 200 and rep.content[:4] == b"%PDF"


def test_api_documents(client):
    files = {"file": ("ar.pdf", make_pdf(["Total debt reduced to Rs 300 crore from Rs 450 crore."]), "application/pdf")}
    up = client.post("/documents/upload", data={"session_id": "api_docs"}, files=files)
    assert up.status_code == 200 and up.json()["pages"] == 1
    bad = client.post("/documents/upload", data={"session_id": "api_docs"},
                      files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert bad.status_code == 422
    q = client.post("/documents/query", json={"session_id": "api_docs", "question": "What is the company's debt position?"})
    assert "[p. 1]" in q.json()["answer"]
