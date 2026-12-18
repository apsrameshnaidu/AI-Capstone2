---
name: "speckit-plan"
description: "Execute the implementation planning workflow using the plan template to generate design artifacts."
argument-hint: "Optional guidance for the planning phase"
compatibility: "Requires spec-kit project structure with .specify/ directory"
metadata:
  author: "github-spec-kit"
  source: "templates/commands/plan.md"
  version: "1.4.9"
user-invocable: true
disable-model-invocation: false
---

Tech stack: Python 3.11, uv, Pydantic, LangGraph, LangChain with Groq (llm.py only), sqlite3, pytest, ruff.

Settings from .env: model, groq-api-key, input-folder; optional reference-db, claims-db, checkpoint-db, reports-folder, remittances-folder.

Architecture:
- Agents (src/claims/agents): intake, output, validation, report, adjudication, payment.
- Graphs: graph.py (intake -> output), validation_graph.py (intake -> validate -> report), adjudication_graph.py (adjudicate -> settle/remit/record, or open_review -> review -> apply_review on pend).
- The CLIs run the graphs; graphs never call each other. adjudicate_cli runs the validation graph once, then the adjudication graph once per valid claim with thread_id = claim ID.
- Graph state is a TypedDict; each node returns only the keys it adds. Adjudication state holds plain dicts so the SqliteSaver checkpointer can save it.
- Pause with interrupt() in review and continue with Command(resume=...). Write the review task in open_review, before the interrupting node.
- Pass connections and model functions into the build_*_graph functions so tests can use in-memory databases and fakes (MemorySaver in tests).

Storage:
- data/reference.db (read-only, seeded by seed_reference --force with synthetic rows): patientDetails, providerDetails, policyDetails, diagnosisCodes, procedureCodes, diagnosisProcedureRules, feeSchedule, policyBenefits, exclusions, adjustmentReasonCodes, decisionRules.
- data/claims.db: adjudications, adjudicationLines, reviewTasks, accumulators, auditLog, payments, remittances.
- data/checkpoints.db: paused claims. reports/ and remittances/: output files. All are git-ignored.

Pricing uses Decimal, rounded half up.
