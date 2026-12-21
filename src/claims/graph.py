"""Feature 001 entry to the agent pipeline: intake -> output (spec 005).

The steps and shared state live in `pipeline_graph.py`; this keeps the feature 001 call.
"""

from collections.abc import Callable

from claims.agents.intake_agent import Extractor
from claims.pipeline_graph import build_pipeline_graph


def build_graph(extract: Extractor | None, write: Callable[[str], None] = print):
    """The pipeline with stop "intake": START -> intake -> output -> END."""
    return build_pipeline_graph(extract, default_stop="intake", write=write)
