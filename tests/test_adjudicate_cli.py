"""Tests for the adjudicate command. Settings, paths and the model are replaced with fakes."""

import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from claims import adjudicate_cli
from claims.config import ConfigError, Settings
from claims.seed_reference import create_schema, seed_adjudication_data, seed_demo_data

FIXTURES = Path(__file__).parent / "fixtures"


def _no_settings() -> Settings:
    raise ConfigError("missing 'model' in .env")


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Path]:
    ref = tmp_path / "ref.db"
    conn = sqlite3.connect(ref)
    create_schema(conn)
    seed_demo_data(conn)
    seed_adjudication_data(conn)
    conn.commit()
    conn.close()
    paths = {
        "ref": ref,
        "claims_db": tmp_path / "data" / "claims.db",
        "checkpoints": tmp_path / "data" / "checkpoints.db",
        "reports": tmp_path / "reports",
        "claims": tmp_path / "claims",
        "remittances": tmp_path / "remittances",
    }
    monkeypatch.setattr(adjudicate_cli, "load_settings", _no_settings)
    monkeypatch.setattr(adjudicate_cli, "load_input_folder", lambda: None)
    monkeypatch.setattr(adjudicate_cli, "load_reference_db", lambda: ref)
    monkeypatch.setattr(adjudicate_cli, "load_claims_db", lambda: paths["claims_db"])
    monkeypatch.setattr(adjudicate_cli, "load_checkpoint_db", lambda: paths["checkpoints"])
    monkeypatch.setattr(adjudicate_cli, "load_reports_folder", lambda: paths["reports"])
    monkeypatch.setattr(adjudicate_cli, "load_remittances_folder", lambda: paths["remittances"])
    paths["claims"].mkdir()
    shutil.copy(FIXTURES / "claim_json.md", paths["claims"] / "claim1.md")
    return paths


def add_prior_auth_claim(folder: Path) -> None:
    """A copy of the JSON claim whose lab line is a chest x-ray (needs prior authorization)."""
    text = (FIXTURES / "claim_json.md").read_text(encoding="utf-8")
    text = text.replace("CLM-2026-00001", "CLM-2026-00003").replace('"87880"', '"71046"')
    (folder / "claim3.md").write_text(text, encoding="utf-8")


def test_run_pays_clean_claim_and_saves_reports(backend, capsys) -> None:
    assert adjudicate_cli.main([str(backend["claims"])]) == 0
    out = capsys.readouterr().out
    assert "Valid claims: 1" in out  # feature 002 summary first
    assert "Adjudication:\nTotal claims: 1\nPay: 1\nPend: 0\nReject: 0\nSkipped: 0" in out
    assert "Plan paid: INR 495.00" in out
    assert "Groq API used: no" in out
    assert len(list(backend["reports"].glob("validation-report-*.json"))) == 1
    saved = list(backend["reports"].glob("adjudication-report-*.json"))
    assert len(saved) == 1
    report = json.loads(saved[0].read_text(encoding="utf-8"))
    assert report["claims"][0]["result"]["outcome"] == "pay"


def test_invalid_claim_is_skipped(backend, capsys) -> None:
    shutil.copy(FIXTURES / "claim_complete.md", backend["claims"] / "free_text.md")  # no model
    assert adjudicate_cli.main(["run", str(backend["claims"])]) == 0
    out = capsys.readouterr().out
    assert "Skipped: 1" in out
    assert "  free_text.md: failed validation" in out


def test_second_run_skips_already_adjudicated(backend, capsys) -> None:
    adjudicate_cli.main([str(backend["claims"])])
    capsys.readouterr()
    assert adjudicate_cli.main([str(backend["claims"])]) == 0
    out = capsys.readouterr().out
    assert "Pay: 0" in out
    assert "  claim1.md: already adjudicated" in out
    assert "Plan paid: none" in out


def test_pend_list_and_resume_pay(backend, capsys) -> None:
    (backend["claims"] / "claim1.md").unlink()
    add_prior_auth_claim(backend["claims"])
    assert adjudicate_cli.main([str(backend["claims"])]) == 0
    out = capsys.readouterr().out
    assert "Pend: 1" in out
    assert "  CLM-2026-00003: PRIOR_AUTH line 2 (prior authorization required)" in out

    assert adjudicate_cli.main(["pending"]) == 0
    out = capsys.readouterr().out
    assert "Pending claims: 1" in out
    assert "CLM-2026-00003: proposed plan paid INR" in out

    args = ["resume", "CLM-2026-00003", "--decision", "pay", "--note", "auth on file"]
    assert adjudicate_cli.main(args) == 0
    out = capsys.readouterr().out
    assert "CLM-2026-00003: pay (decided by reviewer)" in out
    assert "Plan paid: INR" in out

    assert adjudicate_cli.main(["pending"]) == 0
    assert "Pending claims: 0" in capsys.readouterr().out


def test_resume_reject(backend, capsys) -> None:
    (backend["claims"] / "claim1.md").unlink()
    add_prior_auth_claim(backend["claims"])
    adjudicate_cli.main([str(backend["claims"])])
    capsys.readouterr()
    assert adjudicate_cli.main(["resume", "CLM-2026-00003", "--decision", "reject"]) == 0
    out = capsys.readouterr().out
    assert "CLM-2026-00003: reject (decided by reviewer)" in out
    assert "Plan paid: INR 0.00" in out


def test_resume_not_pending_exits_4(backend, capsys) -> None:
    assert adjudicate_cli.main(["resume", "CLM-NOPE", "--decision", "pay"]) == 4
    assert "Error: claim is not pending review: CLM-NOPE" in capsys.readouterr().err


def test_missing_folder_exits_1(backend, tmp_path: Path, capsys) -> None:
    assert adjudicate_cli.main([str(tmp_path / "nope")]) == 1
    assert "Error: folder not found" in capsys.readouterr().err


def test_missing_adjudication_tables_exit_3(backend, capsys) -> None:
    conn = sqlite3.connect(backend["ref"])
    conn.execute('DROP TABLE "decisionRules"')
    conn.commit()
    conn.close()
    assert adjudicate_cli.main([str(backend["claims"])]) == 3
    err = capsys.readouterr().err
    assert "decisionRules" in err and "seed_reference --force" in err


def test_model_settings_build_medical_reviewer(backend, monkeypatch, capsys) -> None:
    built = []
    monkeypatch.setattr(adjudicate_cli, "load_settings", lambda: Settings("m", "k"))
    monkeypatch.setattr(adjudicate_cli, "build_extractor", lambda *a: built.append("x") or None)
    monkeypatch.setattr(
        adjudicate_cli, "build_medical_reviewer", lambda *a: built.append("r") or None
    )
    assert adjudicate_cli.main([str(backend["claims"])]) == 0
    assert built == ["x", "r"]
    assert "k" not in capsys.readouterr().out.split()  # the key is never printed


def test_run_prints_payments_and_writes_remittance(backend, capsys) -> None:
    assert adjudicate_cli.main([str(backend["claims"])]) == 0
    out = capsys.readouterr().out
    assert "Payments: 1 instructed, 0 no payment due" in out
    assert f"Remittances: {backend['remittances']}" in out
    files = list(backend["remittances"].glob("remittance-*.json"))
    assert [f.name for f in files] == ["remittance-CLM-2026-00001.json"]
    remittance = json.loads(files[0].read_text(encoding="utf-8"))
    assert (remittance["payee_type"], remittance["payee_id"]) == ("member", "PAT-10492")


def unknown_mode(backend) -> None:
    """Settlement mode missing from both the policy row and the claim (still valid in 002)."""
    conn = sqlite3.connect(backend["ref"])
    conn.execute(
        'UPDATE "policyDetails" SET settlement_mode = NULL WHERE policy_number = ?',
        ("POL-IND-000001",),
    )
    conn.commit()
    conn.close()
    claim = backend["claims"] / "claim1.md"
    text = claim.read_text(encoding="utf-8")
    claim.write_text(text.replace('"settlement_mode": "reimbursement",', ""), encoding="utf-8")


def test_resume_needs_payee_when_settlement_mode_unknown(backend, capsys) -> None:
    unknown_mode(backend)
    adjudicate_cli.main([str(backend["claims"])])
    assert "SETTLEMENT_MODE (settlement mode unknown)" in capsys.readouterr().out
    assert adjudicate_cli.main(["resume", "CLM-2026-00001", "--decision", "pay"]) == 4
    assert "--payee" in capsys.readouterr().err
    args = ["resume", "CLM-2026-00001", "--decision", "pay", "--payee", "provider"]
    assert adjudicate_cli.main(args) == 0
    out = capsys.readouterr().out
    assert "CLM-2026-00001: pay (decided by reviewer)" in out
    assert "Payment: PAY-CLM-2026-00001 to provider PRV-5555 (instructed)" in out
    assert "Remittance: " in out
