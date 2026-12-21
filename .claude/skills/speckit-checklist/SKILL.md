---
name: "speckit-checklist"
description: "Generate a custom checklist for the current feature based on user requirements."
argument-hint: "Domain or focus area for the checklist"
compatibility: "Requires spec-kit project structure with .specify/ directory"
metadata:
  author: "github-spec-kit"
  source: "templates/commands/checklist.md"
  version: "1.4.9"
user-invocable: true
disable-model-invocation: false
---

Check the requirements quality of the current feature's spec. Do not tick items for the reviewer.

For every feature:
- inputs, outputs, exit codes and error messages are defined and testable
- each requirement has a success and a failure scenario that can be tested offline
- only synthetic data; no PHI in logs, reports or model calls; secrets only in .env

Intake and validation (001, 002):
- every claim schema field has a format rule, and which fields intake owns versus adjudication is clear
- JSON versus Groq reading is defined, including model failures
- each reference field and how it is compared (case, spaces, numbers, dates) is defined
- the report lists valid and invalid fields per claim, the totals and Groq usage

Adjudication and payment (003, 004):
- every rule has an order, an effect from decisionRules and a reason code
- pricing is defined to the cent, with rounding and deductible carry-over
- pay, pend and reject do not overlap; every pend path says how a reviewer resumes it
- the model is limited to codes only, can only pend, and has a confidence threshold
- payee rules, the no-payee refusal and the remittance contents are defined; payments are instructions only

Agent orchestration (005):
- every state key says which step adds it and which steps read it
- each command's stop point and the steps it runs are defined
- outputs, reports, files and exit codes stay the same as before
- a pended claim pauses alone and resume continues only that claim
