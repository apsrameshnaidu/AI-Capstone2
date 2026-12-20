"""Tests for the one agent pipeline with shared state (spec 005).

Offline: no model, in-memory databases and an in-memory checkpointer.
"""

import shutil
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver

from claims import adjudication_db as cdb
from claims.adjudication_graph import build_adjudication_graph, resume_claim
from claims.pipeline_graph import build_pipeline_graph
from tests.adjudication_factories import claims_db, reference_db

FIXTURES = Path(__file__).parent / "fixtures"
ADJUDICATION_KEYS = ("selected", "skipped", "adjudicated", "adjudication_report", "summary")


@pytest.fixture
def env(tmp_path: Path):
    folder = tmp_path / "claims"
    folder.mkdir()
    shutil.copy(FIXTURES / "claim_json.md", folder / "claim1.md")
    lines: list[str] = []
    resources = {
        "ref": reference_db(),
        "claims": claims_db(),
        "checkpointer": MemorySaver(),
        "remittances": tmp_path / "remittances",
        "reports": tmp_path / "reports",
    }

    def build(**overrides):
        return build_pipeline_graph(
            None,
            resources["ref"],
            resources["reports"],
            "memory",
            write=lines.append,
            claims_conn=resources["claims"],
            reviewer=None,
            checkpointer=resources["checkpointer"],
            remittances_folder=resources["remittances"],
            **overrides,
        )

    return {"folder": folder, "lines": lines, "build": build, **resources}


def add_prior_auth_claim(folder: Path) -> None:
    """A copy of the JSON claim whose lab line is a chest x-ray (needs prior authorization)."""
    text = (FIXTURES / "claim_json.md").read_text(encoding="utf-8")
    text = text.replace("CLM-2026-00001", "CLM-2026-00003").replace('"87880"', '"71046"')
    (folder / "claim3.md").write_text(text, encoding="utf-8")


# User story 1: one pipeline runs every agent


def test_full_run_fills_the_shared_state(env) -> None:
    state = env["build"]().invoke({"folder": str(env["folder"]), "stop": "adjudicate"})

    assert state["intake_response"].files_read == 1
    assert len(state["validation_response"].claims) == 1
    assert state["report"].totals.valid_claims == 1
    assert Path(state["report_path"]).is_file()
    assert [claim.claim_id for claim in state["selected"]] == ["CLM-2026-00001"]
    assert state["skipped"] == []
    assert [done.result.outcome for done in state["adjudicated"]] == ["pay"]
    assert state["adjudication_report"].totals.pay == 1
    assert Path(state["adjudication_report_path"]).is_file()
    assert "Plan paid: INR 495.00" in state["summary"]
    assert env["lines"][-1] == state["summary"]


def test_stop_defaults_to_adjudicate(env) -> None:
    state = env["build"]().invoke({"folder": str(env["folder"])})
    assert state["adjudication_report"].totals.claims == 1


def test_invalid_claim_is_skipped_as_failed_validation(env) -> None:
    shutil.copy(FIXTURES / "claim_complete.md", env["folder"] / "free_text.md")  # no model
    state = env["build"]().invoke({"folder": str(env["folder"])})
    reasons = {item.source_file: item.reason for item in state["skipped"]}
    assert reasons == {"free_text.md": "failed validation"}
    assert state["adjudication_report"].totals.skipped == 1


def test_second_run_skips_already_adjudicated(env) -> None:
    graph = env["build"]()
    graph.invoke({"folder": str(env["folder"])})
    state = graph.invoke({"folder": str(env["folder"])})
    assert state["adjudicated"] == []
    assert [item.reason for item in state["skipped"]] == ["already adjudicated"]


def test_empty_folder_gives_empty_reports(env) -> None:
    (env["folder"] / "claim1.md").unlink()
    state = env["build"]().invoke({"folder": str(env["folder"])})
    assert state["adjudication_report"].totals.claims == 0
    assert state["skipped"] == []


# User story 2: the other commands use the same pipeline


def test_stop_intake_runs_only_intake_and_output(env) -> None:
    state = env["build"]().invoke({"folder": str(env["folder"]), "stop": "intake"})
    assert state["intake_response"].files_read == 1
    assert "Summary: 1 file" in state["printed"]
    assert "validation_response" not in state
    assert not env["reports"].exists()


def test_stop_validate_runs_no_adjudication(env) -> None:
    state = env["build"]().invoke({"folder": str(env["folder"]), "stop": "validate"})
    assert state["report"].totals.claims_checked == 1
    assert "Total claims: 1" in state["printed"]
    assert all(key not in state for key in ADJUDICATION_KEYS)
    assert not cdb.is_final(env["claims"], "CLM-2026-00001")


def test_stops_before_adjudication_need_no_adjudication_resources(tmp_path: Path) -> None:
    folder = tmp_path / "claims"
    folder.mkdir()
    shutil.copy(FIXTURES / "claim_json.md", folder / "claim1.md")
    graph = build_pipeline_graph(None, reference_db(), tmp_path / "reports", "memory", write=print)
    state = graph.invoke({"folder": str(folder), "stop": "validate"})
    assert state["report"].totals.valid_claims == 1


# User story 3: pause and resume still work per claim


def test_pended_claim_inside_pipeline_resumes_later(env) -> None:
    add_prior_auth_claim(env["folder"])
    state = env["build"]().invoke({"folder": str(env["folder"])})
    outcomes = {done.claim.claim_id: done.result.outcome for done in state["adjudicated"]}
    assert outcomes == {"CLM-2026-00001": "pay", "CLM-2026-00003": "pend"}
    assert cdb.has_open_review(env["claims"], "CLM-2026-00003")

    later = build_adjudication_graph(
        env["ref"], env["claims"], None, env["checkpointer"], env["remittances"]
    )
    done = resume_claim(later, env["claims"], "CLM-2026-00003", "pay", "auth on file", "demo")
    assert done.result.outcome == "pay"
    assert cdb.is_final(env["claims"], "CLM-2026-00003")

    again = env["build"]().invoke({"folder": str(env["folder"])})
    assert sorted(item.reason for item in again["skipped"]) == ["already adjudicated"] * 2
