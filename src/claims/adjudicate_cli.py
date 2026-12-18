"""Command-line entry point: `python -m claims.adjudicate_cli [run|pending|resume] ...`.

`run [folder]` (the default) reads and validates the folder with the feature 002 graph,
then adjudicates every valid claim. `pending` lists claims waiting for review. `resume`
continues a pended claim with a reviewer's pay or reject. See contracts/cli.md (spec 003).
"""

import argparse
import sqlite3
import sys
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from claims import adjudication_db as cdb
from claims.adjudication_graph import (
    NotPendingError,
    adjudicate_claim,
    build_adjudication_graph,
    resume_claim,
)
from claims.adjudication_models import AdjudicatedClaim, SkippedClaim
from claims.adjudication_ref import check_adjudication_schema
from claims.adjudication_report import (
    adjudication_summary,
    build_adjudication_report,
    format_money,
    save_adjudication_report,
)
from claims.agents.payment_agent import PayeeRequired
from claims.config import (
    ConfigError,
    load_checkpoint_db,
    load_claims_db,
    load_input_folder,
    load_reference_db,
    load_remittances_folder,
    load_reports_folder,
    load_settings,
)
from claims.llm import build_extractor, build_medical_reviewer
from claims.reference_db import ReferenceDbError, check_schema, connect
from claims.validation_graph import build_validation_graph

DEFAULT_FOLDER = Path("documents") / "claims_intake"
COMMANDS = ("run", "pending", "resume")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Adjudicate validated claims: pay, pend or reject."
    )
    sub = parser.add_subparsers(dest="command")
    run = sub.add_parser("run", help="validate and adjudicate a claims folder (default)")
    run.add_argument(
        "folder",
        nargs="?",
        help=f"claims folder (default: 'input-folder' from .env, else {DEFAULT_FOLDER.as_posix()})",
    )
    sub.add_parser("pending", help="list claims waiting for review")
    resume = sub.add_parser("resume", help="resume a pended claim with a reviewer decision")
    resume.add_argument("claim_id")
    resume.add_argument("--decision", required=True, choices=["pay", "reject"])
    resume.add_argument("--note")
    resume.add_argument("--reviewer", default="reviewer")
    resume.add_argument(
        "--payee",
        choices=["provider", "member"],
        help="who is paid; required with pay when the settlement mode is unknown",
    )
    return parser


def _open_reference() -> sqlite3.Connection:
    conn = connect(load_reference_db(), check_same_thread=False)
    try:
        check_schema(conn)
        check_adjudication_schema(conn)
    except ReferenceDbError:
        conn.close()
        raise
    return conn


def _checkpointer() -> SqliteSaver:
    path = load_checkpoint_db()
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))


def _model_functions():
    """Return (extractor, medical reviewer), both None with a note when no model is set."""
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(
            f"Note: {exc}; only JSON claim files can be read and borderline medical "
            "reviews will pend for a person.",
            file=sys.stderr,
        )
        return None, None
    return (
        build_extractor(settings.model, settings.api_key),
        build_medical_reviewer(settings.model, settings.api_key),
    )


def _run(folder_arg: str | None) -> int:
    folder = Path(folder_arg) if folder_arg else (load_input_folder() or DEFAULT_FOLDER)
    if not folder.is_dir():
        print(f"Error: folder not found: {folder}", file=sys.stderr)
        return 1
    try:
        ref_conn = _open_reference()
    except ReferenceDbError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 3
    extract, reviewer = _model_functions()
    claims_conn = cdb.connect_claims_db(load_claims_db())
    checkpointer = _checkpointer()
    try:
        reports = load_reports_folder()
        validation = build_validation_graph(extract, ref_conn, reports, str(load_reference_db()))
        state = validation.invoke({"folder": str(folder)})
        print()
        status = {entry.source_file: entry.status for entry in state["report"].claims}
        remittances = load_remittances_folder()
        graph = build_adjudication_graph(ref_conn, claims_conn, reviewer, checkpointer, remittances)
        done: list[AdjudicatedClaim] = []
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
                done.append(adjudicate_claim(graph, claim))
                continue
            skipped.append(SkippedClaim(source_file=source, claim_id=claim_id, reason=reason))
        report = build_adjudication_report(
            done, skipped, claims_folder=str(folder), remittances_folder=str(remittances)
        )
        path = save_adjudication_report(report, reports)
        print(adjudication_summary(report, path))
    except ReferenceDbError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 3
    finally:
        checkpointer.conn.close()
        claims_conn.close()
        ref_conn.close()
    return 0


def _pending() -> int:
    conn = cdb.connect_claims_db(load_claims_db())
    try:
        items = cdb.list_open_reviews(conn)
    finally:
        conn.close()
    print(f"Pending claims: {len(items)}")
    for item in items:
        amount = format_money({item.currency or "unknown": item.proposed_plan_paid or 0.0})
        print(f"  {item.claim_id}: proposed plan paid {amount}; {'; '.join(item.pend_reasons)}")
    return 0


def _resume(args: argparse.Namespace) -> int:
    try:
        ref_conn = _open_reference()
    except ReferenceDbError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 3
    claims_conn = cdb.connect_claims_db(load_claims_db())
    checkpointer = _checkpointer()
    try:
        graph = build_adjudication_graph(
            ref_conn, claims_conn, None, checkpointer, load_remittances_folder()
        )
        done = resume_claim(
            graph,
            claims_conn,
            args.claim_id,
            args.decision,
            args.note,
            args.reviewer,
            args.payee,
        )
    except (NotPendingError, PayeeRequired) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 4
    finally:
        checkpointer.conn.close()
        claims_conn.close()
        ref_conn.close()
    claim, result = done.claim, done.result
    print(f"{claim.claim_id}: {result.outcome} (decided by {result.decided_by})")
    paid = {claim.currency or "unknown": claim.totals.total_plan_paid or 0.0}
    print(f"Plan paid: {format_money(paid)}")
    if result.payment:
        payment = result.payment
        print(
            f"Payment: {payment.payment_id} to {payment.payee_type} {payment.payee_id} "
            f"({payment.status})"
        )
    if result.remittance_file:
        print(f"Remittance: {result.remittance_file}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the adjudicate command. Returns the exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0] not in COMMANDS and argv[0] not in ("-h", "--help")):
        argv.insert(0, "run")
    args = _parser().parse_args(argv)
    if args.command == "pending":
        return _pending()
    if args.command == "resume":
        return _resume(args)
    return _run(args.folder)


if __name__ == "__main__":
    raise SystemExit(main())
