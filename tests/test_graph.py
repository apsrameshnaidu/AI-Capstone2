"""Tests for the LangGraph wiring between the Intake and Output agents."""

import shutil
from pathlib import Path

from claims.graph import build_graph
from claims.models import ClaimExtraction

FIXTURES = Path(__file__).parent / "fixtures"


def fake_extract(text: str) -> ClaimExtraction:
    return ClaimExtraction(
        claim_id="CLM-T001",
        member_id="MBR-T001" if "Member ID" in text else None,
        provider_npi="1234567890",
        date_of_service="2026-03-15",
        procedure_codes=["99213"],
        billed_amount="150",
    )


def test_graph_runs_intake_then_output(tmp_path: Path) -> None:
    for name in ("claim_complete.md", "claim_missing_member.md"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    written: list[str] = []
    graph = build_graph(fake_extract, written.append)

    state = graph.invoke({"folder": str(tmp_path)})

    response = state["intake_response"]
    assert response.files_read == 2
    assert response.valid_count == 1
    assert response.invalid_count == 1
    assert "Summary: 2 files, 1 valid, 1 invalid" in state["printed"]
    assert written == [state["printed"]]
