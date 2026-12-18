"""Tests for the validate command. Settings, the LLM and paths are replaced with fakes."""

import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from claims import validate_cli
from claims.config import ConfigError, Settings
from claims.seed_reference import create_schema, seed_demo_data
from tests.factories import complete_extraction

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Path]:
    db = tmp_path / "ref.db"
    conn = sqlite3.connect(db)
    create_schema(conn)
    seed_demo_data(conn)
    conn.commit()
    conn.close()
    reports = tmp_path / "reports"
    monkeypatch.setattr(validate_cli, "load_settings", lambda: Settings("m", "k"))
    monkeypatch.setattr(validate_cli, "load_input_folder", lambda: None)
    monkeypatch.setattr(validate_cli, "build_extractor", lambda *a: lambda t: complete_extraction())
    monkeypatch.setattr(validate_cli, "load_reference_db", lambda: db)
    monkeypatch.setattr(validate_cli, "load_reports_folder", lambda: reports)
    claims = tmp_path / "claims"
    claims.mkdir()
    shutil.copy(FIXTURES / "claim_complete.md", claims / "claim_complete.md")
    return {"db": db, "reports": reports, "claims": claims}


def test_valid_folder(backend, capsys: pytest.CaptureFixture) -> None:
    assert validate_cli.main([str(backend["claims"])]) == 0
    out = capsys.readouterr().out
    assert "Total claims: 1" in out
    assert "Groq API used: yes (1 of 1 files)" in out
    assert "Report saved:" in out
    assert len(list(backend["reports"].glob("validation-report-*.json"))) == 1


def test_missing_folder(backend, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    missing = tmp_path / "nope"
    assert validate_cli.main([str(missing)]) == 1
    assert f"Error: folder not found: {missing}" in capsys.readouterr().err


def test_missing_config_marks_free_text_invalid(
    backend, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    def raise_config() -> Settings:
        raise ConfigError("missing 'groq-api-key' in .env")

    monkeypatch.setattr(validate_cli, "load_settings", raise_config)
    assert validate_cli.main([str(backend["claims"])]) == 0
    captured = capsys.readouterr()
    assert (
        "Note: missing 'groq-api-key' in .env; only JSON claim files can be read." in captured.err
    )
    assert "Total claims: 1\nValid claims: 0\nInvalid claims: 1" in captured.out
    assert "Groq API used: no" in captured.out


def test_missing_database(
    backend, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    missing = tmp_path / "none.db"
    monkeypatch.setattr(validate_cli, "load_reference_db", lambda: missing)
    assert validate_cli.main([str(backend["claims"])]) == 3
    assert f"Error: reference database not found: {missing}" in capsys.readouterr().err
    assert not backend["reports"].exists()


def test_database_missing_table(backend, capsys: pytest.CaptureFixture) -> None:
    conn = sqlite3.connect(backend["db"])
    conn.execute('DROP TABLE "patientDetails"')
    conn.commit()
    conn.close()
    assert validate_cli.main([str(backend["claims"])]) == 3
    err = capsys.readouterr().err
    assert "Error: reference database is missing table or column: patientDetails" in err
    assert not backend["reports"].exists()


def test_empty_folder(backend, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    assert validate_cli.main([str(empty)]) == 0
    out = capsys.readouterr().out
    assert "Total claims: 0" in out
    assert "Groq API used: no" in out
    assert len(list(backend["reports"].glob("*.json"))) == 1


def test_two_runs_two_reports(backend) -> None:
    assert validate_cli.main([str(backend["claims"])]) == 0
    assert validate_cli.main([str(backend["claims"])]) == 0
    assert len(list(backend["reports"].glob("*.json"))) == 2


def test_argument_overrides_env_folder(backend, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(validate_cli, "load_input_folder", lambda: tmp_path / "from_env")
    assert validate_cli.main([str(backend["claims"])]) == 0


def test_json_only_folder_does_not_use_groq(backend, capsys: pytest.CaptureFixture) -> None:
    claims = backend["claims"]
    (claims / "claim_complete.md").unlink()
    shutil.copy(FIXTURES / "claim_json.md", claims / "claim_json.md")
    assert validate_cli.main([str(claims)]) == 0
    assert "Groq API used: no" in capsys.readouterr().out
    report_file = next(backend["reports"].glob("validation-report-*.json"))
    report = json.loads(report_file.read_text(encoding="utf-8"))
    assert report["groq_api_used"] is False
    assert report["claims"][0]["read_method"] == "json"
