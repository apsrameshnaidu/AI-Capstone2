# Quickstart: Agent Orchestration with Shared State

Nothing changes for the user. The same commands run the one pipeline with different stop points:

```
uv run python -m claims.cli [folder]              # stop = intake
uv run python -m claims.validate_cli [folder]     # stop = validate
uv run python -m claims.adjudicate_cli [folder]   # stop = adjudicate
uv run python -m claims.adjudicate_cli pending
uv run python -m claims.adjudicate_cli resume <claim_id> --decision pay|reject
```

Check: `uv run pytest tests/test_pipeline_graph.py`.
