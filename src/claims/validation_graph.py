"""Feature 002 entry to the agent pipeline: intake -> validate -> report (spec 005).

The steps and shared state live in `pipeline_graph.py`; this keeps the feature 002 call.
"""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from claims.agents.intake_agent import Extractor
from claims.pipeline_graph import build_pipeline_graph


def build_validation_graph(
    extract: Extractor | None,
    conn: sqlite3.Connection,
    reports_folder: Path,
    reference_database: str,
    write: Callable[[str], None] = print,
):
    """The pipeline with stop "validate": START -> intake -> validate -> report -> END."""
    return build_pipeline_graph(
        extract, conn, reports_folder, reference_database, default_stop="validate", write=write
    )
