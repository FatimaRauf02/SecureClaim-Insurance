"""
LangGraph Orchestrator
------------------------
Wires the five agents into a graph with a checkpoint written to the DB
after EVERY node. This is the direct fix for "Uncontained Cascading
Errors":

  - Each node is wrapped by `_checkpointed`, which persists state.status +
    the full state snapshot to the `claims` collection immediately after
    the node runs (success or failure).
  - If a node raises, the graph does not silently continue to the next
    stage with a partial/corrupt state. Instead it sets status=HALTED,
    records halted_at_stage + halt_reason, persists that, and routing is
    short-circuited straight to manual_review -- a human sees exactly
    which stage failed and why, instead of a downstream stage consuming
    garbage output.
  - Because every node receives the FULL state and only appends to it
    (never mutates prior nodes' fields), a bug in node N can be diagnosed
    without needing to re-run N-1..1: the persisted checkpoint after each
    stage is itself the audit trail of intermediate states.

This graph is intentionally a straight-line pipeline (not a tool-calling
agent loop) because the task is deterministic cross-checking, not
open-ended reasoning -- that determinism is what makes cost scale
linearly with document count instead of blowing up with agent
back-and-forth.
"""
from __future__ import annotations
import logging
from langgraph.graph import StateGraph, END

from app.models.schemas import ClaimState, ClaimStatus, RoutingDecision, DecisionTrailEntry
from app.agents.ingestion_agent import run_ingestion
from app.agents.structuring_agent import run_structuring
from app.agents.verification_agent import run_verification
from app.agents.fraud_scoring_agent import run_fraud_scoring
from app.agents.routing_agent import run_routing
from app.db import mongo

logger = logging.getLogger("secureclaim.pipeline")


def _persist_checkpoint(state: ClaimState) -> None:
    mongo.upsert("claims", "claim_id", state.model_dump(mode="json"))
    for doc in state.documents:
        mongo.upsert("documents", "doc_id", doc.model_dump(mode="json"))
    for entry in state.decision_trail:
        mongo.upsert("decision_trail", "entry_id", entry.model_dump(mode="json"))
    for disc in state.discrepancies:
        mongo.upsert("discrepancies", "discrepancy_id", disc.model_dump(mode="json"))


def _checkpointed(stage_name: str, next_status: ClaimStatus, fn):
    def _node(state: ClaimState) -> ClaimState:
        if state.status == ClaimStatus.HALTED:
            return state  # a prior stage already halted the pipeline; do nothing further
        try:
            state = fn(state)
            state.status = next_status
        except Exception as e:  # noqa: BLE001 - must not let ANY stage crash the bundle
            logger.exception("Stage '%s' failed for claim %s", stage_name, state.claim_id)
            state.status = ClaimStatus.HALTED
            state.halted_at_stage = stage_name
            state.halt_reason = str(e)
            state.decision_trail.append(DecisionTrailEntry(
                claim_id=state.claim_id,
                stage=stage_name,
                statement=f"Stage halted due to an internal error: {e}. "
                          f"Routed to manual review rather than propagating a "
                          f"partial/corrupt result downstream.",
                cites=[],
                confidence=0.0,
            ))
        _persist_checkpoint(state)
        return state
    return _node


def _route_after_halt_check(state: ClaimState) -> str:
    if state.status == ClaimStatus.HALTED:
        return "halted_exit"
    return "continue"


def build_graph(uploaded_files: list[dict]):
    graph = StateGraph(ClaimState)

    graph.add_node(
        "ingestion",
        _checkpointed("ingestion", ClaimStatus.STRUCTURING,
                      lambda s: run_ingestion(s, uploaded_files)),
    )
    graph.add_node("structuring", _checkpointed("structuring", ClaimStatus.VERIFYING, run_structuring))
    graph.add_node("verification", _checkpointed("verification", ClaimStatus.SCORING, run_verification))
    graph.add_node("fraud_scoring", _checkpointed("fraud_scoring", ClaimStatus.ROUTED, run_fraud_scoring))
    graph.add_node("routing", _checkpointed("routing", ClaimStatus.ROUTED, run_routing))
    graph.add_node("halted_exit", _force_manual_review_on_halt)

    graph.set_entry_point("ingestion")

    graph.add_conditional_edges("ingestion", _route_after_halt_check,
                                 {"continue": "structuring", "halted_exit": "halted_exit"})
    graph.add_conditional_edges("structuring", _route_after_halt_check,
                                 {"continue": "verification", "halted_exit": "halted_exit"})
    graph.add_conditional_edges("verification", _route_after_halt_check,
                                 {"continue": "fraud_scoring", "halted_exit": "halted_exit"})
    graph.add_conditional_edges("fraud_scoring", _route_after_halt_check,
                                 {"continue": "routing", "halted_exit": "halted_exit"})
    graph.add_edge("routing", END)
    graph.add_edge("halted_exit", END)

    return graph.compile()


def _force_manual_review_on_halt(state: ClaimState) -> ClaimState:
    state.routing_decision = RoutingDecision.MANUAL_REVIEW
    state.decision_trail.append(DecisionTrailEntry(
        claim_id=state.claim_id,
        stage="halted_exit",
        statement=f"Pipeline halted at stage '{state.halted_at_stage}'. "
                  f"Forced to manual_review; no downstream stage was allowed "
                  f"to run on incomplete/corrupt state.",
        cites=[],
        confidence=0.0,
    ))
    _persist_checkpoint(state)
    return state


def run_pipeline_for_claim(uploaded_files: list[dict], claim_id: str | None = None) -> ClaimState:
    initial_state = ClaimState(claim_id=claim_id) if claim_id else ClaimState()
    app_graph = build_graph(uploaded_files)
    final_state_dict = app_graph.invoke(initial_state)
    # LangGraph returns the state as the same pydantic model / or dict depending
    # on version; normalize:
    if isinstance(final_state_dict, ClaimState):
        return final_state_dict
    return ClaimState(**final_state_dict)
