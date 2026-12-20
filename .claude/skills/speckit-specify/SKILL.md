---
name: "speckit-specify"
description: "Create or update the feature specification from a natural language feature description."
argument-hint: "Describe the feature you want to specify"
compatibility: "Requires spec-kit project structure with .specify/ directory"
metadata:
  author: "github-spec-kit"
  source: "templates/commands/specify.md"
  version: "1.4.9"
user-invocable: true
disable-model-invocation: false
---

Each feature builds on the one before. Use the claim schema in specs/001-claim-intake/data-model.md.

## Feature 001: Claim intake

Intake Agent: read every .md file in input-folder (.env). Parse JSON directly (the whole file, or one fenced JSON block); send anything else to Groq to extract the fields. Check every field's format and list all problems with their field paths. Print the claims as JSON and a summary.

## Feature 002: Claim reference validation

Validation Agent: check patient, provider and policy details against the patientDetails, providerDetails and policyDetails tables (the policy must belong to the patient and cover the service date). Report Agent: save a validation report JSON with valid and invalid fields, and print total, valid and invalid claims and whether Groq was used.

## Feature 003: Claim adjudication

Adjudication Agent: for each valid claim, run the rules in order (effects and reason codes come from the decisionRules table), run a medical review with Groq only for borderline diagnosis and procedure pairs, price each line (allowed, deductible, copay, plan paid), and decide pay, pend or reject. A pended claim pauses until a reviewer runs "resume <claim_id> --decision pay|reject". Skip claims that failed validation, are already final or are already pending. Save an adjudication report and print the totals.

## Feature 004: Claim payment

Payment Agent: for each final claim, write a payment instruction (pay only; payee is the provider for cashless and the member for reimbursement; amount 0 means no_payment_due) and a remittance JSON file, labelled "simplified, not X12 835". If the settlement mode is unknown, resuming with pay needs --payee provider|member.

## Feature 005: Agent orchestration

Use standard agent orchestration for all agents: run them as steps of one LangGraph pipeline that share one state (PipelineState). Each command runs the same pipeline with a stop point (intake, validate or adjudicate). Claim selection moves from the CLI into a pipeline step. Each claim's adjudication keeps its own thread so pause and resume work per claim. No change to outputs, reports, files or exit codes.

Appeals is a later feature (006).
