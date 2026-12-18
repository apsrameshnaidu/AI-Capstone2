"""LangGraph pipeline that hands the Intake Agent's response to the Output Agent."""

from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from claims.agents.intake_agent import Extractor, run_intake
from claims.agents.output_agent import run_output
from claims.models import IntakeResponse


class IntakeState(TypedDict, total=False):
    """Shared graph state passed between the agents."""

    folder: str
    intake_response: IntakeResponse
    printed: str


def build_graph(extract: Extractor | None, write: Callable[[str], None] = print):
    """Compile the graph START -> intake -> output -> END."""

    def intake_node(state: IntakeState) -> IntakeState:
        return {"intake_response": run_intake(Path(state["folder"]), extract)}

    def output_node(state: IntakeState) -> IntakeState:
        return {"printed": run_output(state["intake_response"], write)}

    graph = StateGraph(IntakeState)
    graph.add_node("intake", intake_node)
    graph.add_node("output", output_node)
    graph.add_edge(START, "intake")
    graph.add_edge("intake", "output")
    graph.add_edge("output", END)
    return graph.compile()
