"""Per-claim adjudication graph (spec 003) with settlement and remittance (spec 004).

START -> adjudicate -> pay: settle -> remit -> record -> END
                    -> reject: remit -> record -> END
                    -> pend: open_review -> review (interrupt) -> apply_review -> pay | reject

One graph run per claim, `thread_id` = claim ID, so a paused claim waits on its own.
State holds plain dicts so any checkpointer can save it. The review task is written in
`open_review`, before the interrupting node, because LangGraph re-runs the interrupting
node from its start when the claim is resumed.
"""

import sqlite3
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from claims import adjudication_db as cdb
from claims.adjudication_models import AdjudicatedClaim
from claims.agents.adjudication_agent import (
    MedicalReviewer,
    adjudicate,
    claim_context,
    deny_all,
    reviewer_pay,
)
from claims.agents.payment_agent import (
    PayeeRequired,
    build_remittance,
    save_remittance,
    settle,
)
from claims.models import ClaimRecord

DECISIONS = ("pay", "reject")
PAYEES = ("provider", "member")


class NotPendingError(Exception):
    """Raised when a resume is asked for a claim that is not waiting for review."""


class AdjudicationState(TypedDict, total=False):
    claim: dict[str, Any]
    adjudicated: dict[str, Any]
    decision: dict[str, Any]


def _load(state: AdjudicationState) -> AdjudicatedClaim:
    return AdjudicatedClaim.model_validate(state["adjudicated"])


def _route(state: AdjudicationState) -> str:
    return _load(state).result.outcome


def build_adjudication_graph(
    ref_conn: sqlite3.Connection,
    claims_conn: sqlite3.Connection,
    reviewer: MedicalReviewer | None,
    checkpointer,
    remittances_folder: Path,
):
    """Compile the adjudication graph with the given checkpointer."""

    def adjudicate_node(state: AdjudicationState) -> AdjudicationState:
        claim = ClaimRecord.model_validate(state["claim"])
        done = adjudicate(claim, ref_conn, claims_conn, reviewer)
        cdb.audit(claims_conn, claim.claim_id or "", "decide", "auto", done.result.outcome)
        return {"adjudicated": done.model_dump()}

    def open_review_node(state: AdjudicationState) -> AdjudicationState:
        done = _load(state)
        cdb.open_review(
            claims_conn,
            done.claim.claim_id or "",
            done.result.pend_reasons,
            done.claim.totals.total_plan_paid,
            done.claim.currency,
        )
        return {}

    def review_node(state: AdjudicationState) -> AdjudicationState:
        done = _load(state)
        decision = interrupt(
            {
                "claim_id": done.claim.claim_id,
                "pend_reasons": done.result.pend_reasons,
                "proposed_plan_paid": done.claim.totals.total_plan_paid,
                "currency": done.claim.currency,
            }
        )
        return {"decision": decision}

    def apply_review_node(state: AdjudicationState) -> AdjudicationState:
        done, decision = _load(state), state["decision"]
        note, who = decision.get("note"), decision.get("reviewer")
        if decision["decision"] == "pay":
            final = reviewer_pay(done, ref_conn, claims_conn, note, who)
        else:
            final = deny_all(done, ref_conn, note, who)
        claim_id = final.claim.claim_id or ""
        cdb.resolve_review(claims_conn, claim_id, decision["decision"], note, who)
        cdb.audit(claims_conn, claim_id, "review", who or "reviewer", decision["decision"])
        return {"adjudicated": final.model_dump()}

    def settle_node(state: AdjudicationState) -> AdjudicationState:
        done = _load(state)
        mode = claim_context(done.claim, ref_conn, claims_conn).settlement_mode
        payee = (state.get("decision") or {}).get("payee")
        done.result.payment = settle(done, mode, payee)
        return {"adjudicated": done.model_dump()}

    def remit_node(state: AdjudicationState) -> AdjudicationState:
        done = _load(state)
        path = save_remittance(build_remittance(done, ref_conn), remittances_folder)
        done.result.remittance_file = str(path)
        return {"adjudicated": done.model_dump()}

    def record_node(state: AdjudicationState) -> AdjudicationState:
        done = _load(state)
        cdb.record_final(claims_conn, done)
        policy = done.claim.patient.policy if done.claim.patient else None
        if done.result.outcome == "pay" and policy and policy.policy_number:
            applied = sum(
                item.adjudication.deductible_applied or 0.0
                for item in done.claim.line_items
                if item.adjudication
            )
            year = int((done.claim.service_date_start or "0")[:4] or 0)
            if applied:
                cdb.add_deductible(claims_conn, policy.policy_number, year, round(applied, 2))
        cdb.audit(claims_conn, done.claim.claim_id or "", "record", "system", done.result.outcome)
        return {}

    graph = StateGraph(AdjudicationState)
    graph.add_node("adjudicate", adjudicate_node)
    graph.add_node("open_review", open_review_node)
    graph.add_node("review", review_node)
    graph.add_node("apply_review", apply_review_node)
    graph.add_node("settle", settle_node)
    graph.add_node("remit", remit_node)
    graph.add_node("record", record_node)
    graph.add_edge(START, "adjudicate")
    graph.add_conditional_edges(
        "adjudicate", _route, {"pay": "settle", "reject": "remit", "pend": "open_review"}
    )
    graph.add_edge("open_review", "review")
    graph.add_edge("review", "apply_review")
    graph.add_conditional_edges("apply_review", _route, {"pay": "settle", "reject": "remit"})
    graph.add_edge("settle", "remit")
    graph.add_edge("remit", "record")
    graph.add_edge("record", END)
    return graph.compile(checkpointer=checkpointer)


def _config(claim_id: str) -> dict:
    return {"configurable": {"thread_id": claim_id}}


def _needs_payee(graph, claim_id: str) -> bool:
    """True when the paused claim failed the SETTLEMENT_MODE rule (spec 004 FR-003)."""
    values = graph.get_state(_config(claim_id)).values
    if "adjudicated" not in values:
        return False
    trace = AdjudicatedClaim.model_validate(values["adjudicated"]).result.rule_trace
    return any(c.rule == "SETTLEMENT_MODE" and c.result == "fail" for c in trace)


def adjudicate_claim(graph, claim: ClaimRecord) -> AdjudicatedClaim:
    """Run one claim. A pended claim comes back with outcome `pend` and stays paused."""
    state = graph.invoke({"claim": claim.model_dump()}, _config(claim.claim_id or ""))
    return AdjudicatedClaim.model_validate(state["adjudicated"])


def resume_claim(
    graph,
    claims_conn: sqlite3.Connection,
    claim_id: str,
    decision: str,
    note: str | None,
    reviewer: str | None,
    payee: str | None = None,
) -> AdjudicatedClaim:
    """Resume a pended claim with the reviewer's pay or reject (spec 003 FR-010).

    A pay for a claim pended on SETTLEMENT_MODE needs `payee` (spec 004 FR-003); without
    it PayeeRequired is raised before anything changes.
    """
    if decision not in DECISIONS:
        raise ValueError("decision must be pay or reject")
    if payee is not None and payee not in PAYEES:
        raise ValueError("payee must be provider or member")
    if not cdb.has_open_review(claims_conn, claim_id):
        raise NotPendingError(f"claim is not pending review: {claim_id}")
    if decision == "pay" and payee is None and _needs_payee(graph, claim_id):
        raise PayeeRequired(
            f"settlement mode unknown for {claim_id}; resume with --payee provider or member"
        )
    resume = {"decision": decision, "note": note, "reviewer": reviewer, "payee": payee}
    state = graph.invoke(Command(resume=resume), _config(claim_id))
    return AdjudicatedClaim.model_validate(state["adjudicated"])
