---
name: "speckit-constitution"
description: "Create or update the project constitution from interactive or provided principle inputs."
argument-hint: "Principles or values for the project constitution"
compatibility: "Requires spec-kit project structure with .specify/ directory"
metadata:
  author: "github-spec-kit"
  source: "templates/commands/constitution.md"
  version: "1.4.9"
user-invocable: true
disable-model-invocation: false
---

Keep it simple. Build a CLI-only agentic application for health insurance claims: intake, reference validation, adjudication and payment. No web app.

Principles:
1. Agents are plain Python functions. They run as steps of one LangGraph pipeline and share one state; no agent passes results to another directly. LangChain and Groq are used only in llm.py.
2. All rules, pricing and decisions are plain Python and explainable (rule trace and reason codes). The AI model never decides pay or reject and never computes amounts.
3. Every feature has basic offline tests (a success and a failure case, no network or API key) and passes ruff.
4. Synthetic data only; never commit real member data or PHI. Secrets stay in .env, out of git. Send only codes and descriptions to the model, never patient details.
5. Payment records are instructions only; never connect to a real payment system.
