## Phase 4 — Orchestration and Execution Reliability

Vastukaar includes a structured orchestration layer that transforms user requests into multi-step execution plans and coordinates their execution.

### Core capabilities

- **Structured planning:** Generates and validates execution plans with task dependencies.
- **Dependency-aware orchestration:** Executes ready steps and blocks dependent tasks when prerequisites fail.
- **Execution management:** Tracks pending, in-progress, completed, failed and blocked states.
- **Structured execution results:** Records individual execution attempts through `StepResult`.
- **Verification awareness:** Separates successful execution from independently verified correctness.
- **Execution budgets:** Enforces configurable limits on Agent calls.
- **Observability:** Tracks LLM requests, latency, tool usage, failures, context size and execution duration.
- **Repository inventory:** Recursively inventories workspace files and directories while applying configured exclusions and bounded output limits.

### Architecture

The orchestration layer consists of:

`Planner → Orchestrator → ExecutionManager → ExecutionContext → Agent`

Execution results are represented through `StepResult`, while `ExecutionTelemetry` provides operational metrics.

`ExecutionContext.step_results` serves as the canonical source of execution-attempt history.

### Testing

Latest Phase 4 regression results:

- 281 tests passed.
- 4 tests skipped.
- 0 tests failed.

A real-world recursive workspace inventory smoke test also completed successfully, with its results independently compared against the filesystem.

See [`docs/phase_4_orchestration.md`](docs/phase_4_orchestration.md) for the detailed architecture, execution lifecycle, telemetry design, validation results and known limitations.