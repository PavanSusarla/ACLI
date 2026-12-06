# ACLI offline intelligence evaluations

These labelled Promptfoo cases run the real LangGraph pipeline with a deterministic structured-output fixture. They gate taxonomy enforcement, evidence grounding, UNKNOWN handling, prompt-injection review behavior, and the reviewed prompt safety clauses without selecting a live model or sending customer data to a provider.

This is a contract and guardrail regression suite. It does not measure a live model's classification accuracy. Once an inference provider is approved under ADR-002, add a separate model-backed dataset and scoring threshold without replacing these deterministic cases.

From the repository root, run:

```powershell
$env:PROMPTFOO_PYTHON = (Resolve-Path .venv\Scripts\python.exe).Path
npx --yes promptfoo@0.127.0 eval --config evals/promptfooconfig.yaml --no-cache --no-share --no-write
```

The CI job pins Promptfoo 0.127.0 and disables telemetry, update checks, sharing, remote generation, and result writes.
