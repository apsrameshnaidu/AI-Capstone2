"""One agent pipeline with shared state (spec 005).

START -> intake -> stop "intake":  output -> END
                -> otherwise:      validate -> report -> stop "validate": END
                                                      -> otherwise: select -> adjudicate_claims
                                                                    -> adjudication_report -> END

Every agent is a step of this graph and reads and writes one `PipelineState`. Each selected
claim still runs in the per-claim adjudication graph (thread_id = claim ID) so a pended claim
pauses on its own and can be resumed later by claim ID (research.md Decision 2).
"""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from claims import adjudication_db as cdb
from claims.adjudication_graph import adjudicate_claim, build_adjudication_graph
from claims.adjudication_models import AdjudicatedClaim, AdjudicationReport, SkippedClaim
from claims.adjudication_report import (
    adjudication_summary,
    build_adjudication_report,
    save_adjudication_report,
)
from claims.agents.adjudication_agent import MedicalReviewer
from claims.agents.intake_agent import Extractor, run_intake
from claims.agents.output_agent import run_output
from claims.agents.report_agent import run_report
from claims.agents.validation_agent import run_validation
from claims.models import ClaimRecord, IntakeResponse
from claims.validation_models import ValidationReport, ValidationResponse

Stop = Literal["intake", "validate", "adjudicate"]


class PipelineState(TypedDict, total=False):
    """The state shared by every agent (data-model.md `PipelineState`)."""

    folder: str
    stop: Stop
    intake_response: IntakeResponse
    printed: str
    validation_response: ValidationResponse
    report: ValidationReport
    report_path: str
    selected: list[ClaimRecord]
    skipped: list[SkippedClaim]
    adjudicated: list[AdjudicatedClaim]
    adjudication_report: AdjudicationReport
    adjudication_report_path: str
    summary: str


def build_pipeline_graph(
    extract: Extractor | None,
    ref_conn: sqlite3.Connection | None = None,
    reports_folder: Path | None = None,
    reference_database: str = "",
    *,
    default_stop: Stop = "adjudicate",
    write: Callable[[str], None] = print,
    claims_conn: sqlite3.Connection | None = None,
    reviewer: MedicalReviewer | None = None,
    checkpointer=None,
    remittances_folder: Path | None = None,
):
    """Compile the pipeline.

    `default_stop` is used when the input state has no `stop`. Stop "intake" needs only
    `extract`; stop "validate" also needs the reference connection and reports folder; stop
    "adjudicate" also needs the claims connection, checkpointer and remittances folder.
    """
    claim_graph = None
    if claims_conn is not None and checkpointer is not None and remittances_folder is not None:
        claim_graph = build_adjudication_graph(
            ref_conn, claims_conn, reviewer, checkpointer, remittances_folder
        )

    def intake_node(state: PipelineState) -> PipelineState:
        return {"intake_response": run_intake(Path(state["folder"]), extract)}

    def output_node(state: PipelineState) -> PipelineState:
        return {"printed": run_output(state["intake_response"], write)}

    def validate_node(state: PipelineState) -> PipelineState:
        return {"validation_response": run_validation(state["intake_response"], ref_conn)}

    def report_node(state: PipelineState) -> PipelineState:
        report, path, text = run_report(
            state["intake_response"],
            state["validation_response"],
            claims_folder=state["folder"],
            reference_database=reference_database,
            reports_folder=reports_folder,
            write=write,
        )
        return {"report": report, "report_path": str(path), "printed": text}

    def select_node(state: PipelineState) -> PipelineState:
        if claims_conn is None:
            raise ValueError("stop 'adjudicate' needs claims_conn, checkpointer and remittances")
        status = {entry.source_file: entry.status for entry in state["report"].claims}
        selected: list[ClaimRecord] = []
        skipped: list[SkippedClaim] = []
        for claim in state["intake_response"].claims:
            source, claim_id = claim.intake.source_file, claim.claim_id
            if status.get(source) != "valid" or not claim_id:
                reason = "failed validation"
            elif cdb.is_final(claims_conn, claim_id):
                reason = "already adjudicated"
            elif cdb.has_open_review(claims_conn, claim_id):
                reason = "already pending"
            else:
                selected.append(claim)
                continue
            skipped.append(SkippedClaim(source_file=source, claim_id=claim_id, reason=reason))
        return {"selected": selected, "skipped": skipped}

    def adjudicate_claims_node(state: PipelineState) -> PipelineState:
        if claim_graph is None:
            raise ValueError("stop 'adjudicate' needs claims_conn, checkpointer and remittances")
        return {"adjudicated": [adjudicate_claim(claim_graph, c) for c in state["selected"]]}

    def adjudication_report_node(state: PipelineState) -> PipelineState:
        report = build_adjudication_report(
            state["adjudicated"],
            state["skipped"],
            claims_folder=state["folder"],
            remittances_folder=str(remittances_folder),
        )
        path = save_adjudication_report(report, reports_folder)
        summary = adjudication_summary(report, path)
        write("")
        write(summary)
        return {
            "adjudication_report": report,
            "adjudication_report_path": str(path),
            "summary": summary,
        }

    def after_intake(state: PipelineState) -> str:
        return "output" if state.get("stop", default_stop) == "intake" else "validate"

    def after_report(state: PipelineState) -> str:
        return END if state.get("stop", default_stop) == "validate" else "select"

    graph = StateGraph(PipelineState)
    graph.add_node("intake", intake_node)
    graph.add_node("output", output_node)
    graph.add_node("validate", validate_node)
    graph.add_node("report", report_node)
    graph.add_node("select", select_node)
    graph.add_node("adjudicate_claims", adjudicate_claims_node)
    graph.add_node("adjudication_report", adjudication_report_node)
    
    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", after_intake, ["output", "validate"])
    graph.add_edge("output", END)
    graph.add_edge("validate", "report")
    graph.add_conditional_edges("report", after_report, ["select", END])
    graph.add_edge("select", "adjudicate_claims")
    graph.add_edge("adjudicate_claims", "adjudication_report")
    graph.add_edge("adjudication_report", END)
    return graph.compile()
