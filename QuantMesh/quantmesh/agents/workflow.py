"""LangGraph orchestration of the five QuantMesh agents.

Honest classification (also shown in the UI and docs/AGENT_ARCHITECTURE.md):
* Supervisor Agent ............ deterministic rule-based router (validates input, routes via conditional
                                edges based on workflow state, stops on fatal errors). No LLM.
* Data Intelligence Agent ..... deterministic tool node (data collection, SQL, cleaning, features).
* Quantitative Analysis Agent . deterministic tool node (model inference, fallbacks, risk).
* Financial RAG Agent ......... retrieval node; uses an LLM for answer generation ONLY if configured,
                                otherwise an extractive method. Skipped when RAG is disabled.
* Portfolio Strategy Agent .... deterministic tool node (optimisation, backtest, scoring, allocation).
None of them lets an LLM produce numbers, weights or constraints. The whole workflow runs without an API key.
"""
from __future__ import annotations

import operator
import time
import traceback
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, StateGraph

from quantmesh.services import steps

AGENTS = ["Supervisor Agent", "Data Intelligence Agent", "Quantitative Analysis Agent",
          "Financial RAG Agent", "Portfolio Strategy Agent"]
AGENT_KIND = {
    "Supervisor Agent": "Deterministic rule-based router (LangGraph conditional edges)",
    "Data Intelligence Agent": "Deterministic tool node",
    "Quantitative Analysis Agent": "Deterministic tool node",
    "Financial RAG Agent": "Retrieval node; LLM answer generation only if an API key is configured",
    "Portfolio Strategy Agent": "Deterministic tool node",
}


class WorkflowState(TypedDict, total=False):
    inputs: dict
    request: Any
    analysis_id: str
    validated: bool
    data: dict
    quant: dict
    rag: dict
    portfolio: dict
    done: Annotated[list, operator.add]
    logs: Annotated[list, operator.add]
    fatal_error: str


def _log(agent: str, status: str, task: str, started: float, inp: str, out: str,
         warnings: list[str] | None = None, error: str | None = None) -> dict:
    return {"Agent": agent, "Status": status, "Task": task,
            "Started_At": datetime.fromtimestamp(started, timezone.utc).strftime("%H:%M:%S"),
            "Duration_Seconds": round(time.time() - started, 3), "Input_Summary": inp, "Output_Summary": out,
            "Warnings": " | ".join(w for w in (warnings or []) if w), "Error": error or ""}


# ------------------------------------------------------------------------------------------- nodes
def supervisor(state: WorkflowState) -> dict:
    if state.get("validated"):
        return {}
    t0 = time.time()
    req = state["request"]
    try:
        req, warnings = steps.validate_request(req)
        return {"request": req, "validated": True,
                "logs": [_log("Supervisor Agent", "Completed", "Validate configuration and plan routing", t0,
                              f"{len(req.stocks)} stocks, ₹{req.investment_amount:,.0f}, risk {req.risk_tolerance}%, "
                              f"cap {req.max_allocation}%",
                              "Route: Data -> Quant -> " + ("RAG -> " if req.enable_rag else "") + "Portfolio",
                              warnings)]}
    except Exception as exc:
        return {"fatal_error": str(exc), "validated": False,
                "logs": [_log("Supervisor Agent", "Failed", "Validate configuration", t0, "request", "", None, str(exc))]}


def route(state: WorkflowState) -> str:
    """Conditional edge: decide the next agent from the current state."""
    done = set(state.get("done", []))
    if state.get("fatal_error"):
        return "finish"
    if "data" not in done:
        return "data_agent"
    if "quant" not in done:
        return "quant_agent"
    if state["request"].enable_rag and "rag" not in done:
        return "rag_agent"
    if "portfolio" not in done:
        return "portfolio_agent"
    return "finish"


def _guard(agent: str, key: str, task: str, fn, inp_fn, out_fn):
    def node(state: WorkflowState) -> dict:
        t0 = time.time()
        try:
            result = fn(state)
            return {key: result, "done": [key],
                    "logs": [_log(agent, "Completed", task, t0, inp_fn(state), out_fn(result), result.get("warnings"))]}
        except Exception as exc:
            if key == "rag":  # optional component: failure is non-fatal
                return {key: {"error": str(exc)}, "done": [key],
                        "logs": [_log(agent, "Failed (non-fatal)", task, t0, inp_fn(state), "", None, str(exc))]}
            return {"fatal_error": f"{agent}: {exc}", "done": [key],
                    "logs": [_log(agent, "Failed", task, t0, inp_fn(state), "", None,
                                  f"{exc}\n{traceback.format_exc(limit=2)}")]}
    return node


def _rag(state: WorkflowState) -> dict:
    from quantmesh.rag.finsight import FinSight

    req = state["request"]
    if state.get("inputs") is not None:
        from quantmesh.rag.statements import analyse
        return analyse(state["inputs"]["reports"],state["data"]["cleaned"])
    fs = FinSight(req.session_id)
    docs = fs.documents()
    if not docs:
        return {"documents": [], "insights": [], "answers": [],
                "warnings": ["RAG enabled but no documents uploaded in this session."]}
    answers = [{"question": q, **fs.ask(q)} for q in req.rag_questions]
    return {"documents": docs, "insights": fs.extract_insights(), "answers": answers,
            "embedding_method": fs.embedder.method, "warnings": []}


data_agent = _guard("Data Intelligence Agent", "data", "Collect, store, integrate, clean and engineer features",
                    lambda st: steps.data_step(st["request"],inputs=st.get("inputs")),
                    lambda st: ", ".join(st["request"].stocks),
                    lambda r: f"{len(r['stocks'])} stocks ready, {len(r['cleaned'])} cleaned rows, latest {r['latest_date']}")
quant_agent = _guard("Quantitative Analysis Agent", "quant", "Expected returns (model or fallback) and risk analysis",
                     lambda st: steps.quant_step(st["data"]),
                     lambda st: f"{len(st['data']['features'])} feature rows",
                     lambda r: f"{(r['predictions']['Method'].str.startswith('ML')).sum()} ML / "
                               f"{(~r['predictions']['Method'].str.startswith('ML')).sum()} fallback forecasts; "
                               f"covariance {r['cov_info']['method']}")
rag_agent = _guard("Financial RAG Agent", "rag", "Retrieve cited insights from uploaded financial documents",
                   _rag, lambda st: f"session {st['request'].session_id}",
                   lambda r: f"{len(r.get('documents', []))} documents, {len(r.get('answers', []))} answers")
portfolio_agent = _guard("Portfolio Strategy Agent", "portfolio", "Optimise 5 strategies, backtest, recommend, allocate",
                         lambda st: steps.portfolio_step(st["request"], st["data"], st["quant"],st.get("rag")),
                         lambda st: f"risk {st['request'].risk_tolerance}%, cap {st['request'].max_allocation}%",
                         lambda r: f"recommended {r['recommended']}; "
                                   f"{sum(1 for v in r['strategies'].values() if v['success'])}/5 feasible")


def finish(state: WorkflowState) -> dict:
    logs = []
    req = state.get("request")
    if req is not None and not req.enable_rag and state.get("validated"):
        t0 = time.time()
        logs.append(_log("Financial RAG Agent", "Skipped", "Document analysis disabled by user", t0, "-",
                         "Skipped by supervisor routing (RAG disabled)"))
    return {"logs": logs}


def build_graph():
    g = StateGraph(WorkflowState)
    g.add_node("supervisor", supervisor)
    g.add_node("data_agent", data_agent)
    g.add_node("quant_agent", quant_agent)
    g.add_node("rag_agent", rag_agent)
    g.add_node("portfolio_agent", portfolio_agent)
    g.add_node("finish", finish)
    g.set_entry_point("supervisor")
    targets = {n: n for n in ["data_agent", "quant_agent", "rag_agent", "portfolio_agent", "finish"]}
    g.add_conditional_edges("supervisor", route, targets)
    for n in ["data_agent", "quant_agent", "rag_agent", "portfolio_agent"]:
        g.add_edge(n, "supervisor")
    g.add_edge("finish", END)
    return g.compile()


_GRAPH = None


def run_workflow(request, analysis_id: str, inputs=None) -> WorkflowState:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH.invoke({"inputs":inputs,"request": request, "analysis_id": analysis_id, "done": [], "logs": []},
                         config={"recursion_limit": 25})
