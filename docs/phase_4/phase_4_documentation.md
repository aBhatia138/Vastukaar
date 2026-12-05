# Phase 4 — Orchestration, Execution Reliability and Observability

## 1. Overview

Phase 4 introduces the orchestration and execution-management layer of Vastukaar, transforming it from an individual AI agent into a structured, multi-step autonomous software engineering system.

The primary objectives of this phase are:

- Decompose user requests into structured execution plans.
- Execute plan steps while respecting task dependencies.
- Maintain structured execution state and attempt history.
- Handle failures without unnecessarily abandoning independent tasks.
- Enforce execution budgets.
- Distinguish successful execution from independently verified results.
- Collect execution telemetry and expose operational metrics.
- Provide structured reports describing execution outcomes.

The central design principle is that planning, execution, state management and observability have distinct responsibilities.

## 2. Architecture

The principal components introduced or integrated in this phase are:

| Component | Responsibility |
|---|---|
| Planner | Converts user requests into validated execution plans. |
| TaskPlan | Represents the overall goal and its ordered plan steps. |
| PlanStep | Represents an individual task and its dependencies. |
| Orchestrator | Coordinates planning, execution and final result generation. |
| ExecutionManager | Controls step readiness, execution transitions and dependency failures. |
| ExecutionContext | Maintains the state and structured execution results of a run. |
| Agent | Executes individual steps using the LLM and registered tools. |
| StepResult | Records the outcome of an individual execution attempt. |
| ExecutionTelemetry | Records operational metrics throughout execution. |
| OrchestrationResult | Represents the final structured outcome of an orchestration run. |

### 2.1 High-level execution architecture

The execution lifecycle follows this structure:

User Request  
↓  
Planner  
↓  
TaskPlan  
↓  
Orchestrator  
↓  
ExecutionManager  
↓  
ExecutionContext  
↓  
Agent  
↓  
LLM Provider and Tool Registry  
↓  
StepResult  
↓  
OrchestrationResult

ExecutionTelemetry observes the planning and execution process and produces a summary of operational metrics.

### 2.2 Separation of responsibilities

**Planner**

The Planner is responsible for determining how a request should be accomplished.

It generates a structured plan containing a goal and individual steps, including their dependencies.

Generated plans are validated against a JSON schema and converted into the internal TaskPlan representation.

The Planner also enforces sequential step IDs beginning at 1 for generated plans.

The Planner does not execute repository operations itself.

**Orchestrator**

The Orchestrator coordinates the complete execution lifecycle.

Its responsibilities include:

- Creating the execution telemetry instance.
- Requesting a plan from the Planner.
- Initializing execution state.
- Selecting ready steps.
- Constructing execution prompts.
- Invoking the Agent.
- Recording structured execution outcomes.
- Handling execution budgets and terminal conditions.
- Finalizing telemetry.
- Producing the final OrchestrationResult.

**ExecutionManager**

The ExecutionManager controls the state transitions of individual plan steps.

It determines which steps are ready based on their dependencies and prevents dependent steps from executing when their prerequisites have failed.

Independent steps can continue after another step fails.

**ExecutionContext**

ExecutionContext maintains the state associated with a particular orchestration run.

It includes:

- The original user request.
- The execution plan.
- The currently executing step ID.
- Execution observations.
- Structured StepResult records.

The `step_results` collection is the canonical source of execution-attempt history.

A separate, duplicated execution-history collection is deliberately avoided.

**Agent**

The Agent performs the actual work associated with an individual plan step.

It receives the step-specific prompt, shared execution telemetry and current plan step ID.

It can interact with the repository through the registered tool infrastructure.

The Agent is responsible for executing the requested work, not for independently proving that the work is correct.

## 3. Planning and execution lifecycle

A typical orchestration run follows these stages.

### Stage 1 — Request validation

The Orchestrator validates the incoming user request and rejects empty requests.

### Stage 2 — Plan generation

The Planner receives the original request and generates a structured execution plan.

The generated plan is validated before execution begins.

### Stage 3 — Execution initialization

The Orchestrator creates an ExecutionContext and initializes the ExecutionManager.

A shared ExecutionTelemetry instance is used throughout the run.

### Stage 4 — Ready-step selection

The ExecutionManager identifies steps whose dependencies have been completed.

A step cannot execute while its prerequisites remain incomplete.

### Stage 5 — Agent execution

The Orchestrator constructs a prompt containing the original request, current step instructions and relevant previous execution context.

The Agent receives:

- The step-specific prompt.
- Shared telemetry.
- The current step ID.

The Agent then interacts with the LLM provider and tools as necessary.

### Stage 6 — Result recording

The Orchestrator records the execution outcome as a StepResult.

Successful execution and failed execution are both recorded.

Attempt numbers are maintained sequentially for each step.

### Stage 7 — Dependency and failure handling

When a step fails, its dependent steps become blocked.

Independent steps remain eligible for execution.

This allows the system to preserve useful progress instead of treating every failure as a failure of the entire plan.

### Stage 8 — Termination

Execution terminates when all steps reach terminal states, the execution budget is exhausted, or the system determines that execution is stalled.

### Stage 9 — Final result generation

The Orchestrator produces an OrchestrationResult containing the overall status, plan, structured step results, execution history information and telemetry summary.

Telemetry is finalized even when planning or execution raises an exception.

## 4. Execution state management

### 4.1 Plan step states

Individual plan steps use the following states:

| State | Meaning |
|---|---|
| PENDING | The step has not started. |
| IN_PROGRESS | The step is currently being executed. |
| COMPLETED | The Agent returned a successful execution response. |
| FAILED | Execution of the step failed. |
| BLOCKED | A prerequisite failed, preventing execution. |

### 4.2 Orchestration terminal states

The overall orchestration process distinguishes several outcomes:

| Status | Meaning |
|---|---|
| COMPLETED | All plan steps completed successfully. |
| PARTIAL_FAILURE | Some steps failed, while other steps completed. |
| FAILED | The execution resulted in total failure. |
| BUDGET_EXHAUSTED | The maximum permitted Agent calls were reached before execution finished. |
| STALLED | The plan contains unfinished steps but no further valid progress can be made. |

These states distinguish successful execution, partial progress, complete failure and resource limitations.

### 4.3 Dependency handling

The execution system respects dependencies declared in the TaskPlan.

For example:

- Step 1: Inspect repository.
- Step 2: Identify failing tests. Depends on Step 1.
- Step 3: Inspect dependencies. Independent of Step 1 and Step 2.

If Step 1 fails:

- Step 2 becomes BLOCKED.
- Step 3 remains eligible for execution.

This dependency-aware behavior prevents unnecessary cascading failures.

### 4.4 Execution budgets

The Orchestrator supports a configurable maximum number of Agent calls through `max_agent_calls`.

The budget prevents unbounded execution and limits resource consumption.

The configuration rejects non-positive values and non-integer values, including booleans.

When the budget is exhausted, unfinished steps remain unfinished rather than being incorrectly marked as completed.

The current implementation does not automatically retry failed steps.

## 5. Structured execution results

### 5.1 StepResult

StepResult represents the outcome of an individual execution attempt.

It records information such as:

- Step ID.
- Attempt number.
- Execution status.
- Verification status.
- Agent response.
- Error information.
- Evidence records.

This provides a structured representation of execution outcomes instead of relying exclusively on unstructured textual logs.

### 5.2 Execution status

The execution outcome is represented separately from verification.

| Execution status | Meaning |
|---|---|
| SUCCEEDED | The execution attempt succeeded. |
| PARTIAL | The execution achieved only part of its intended result. |
| FAILED | The execution attempt failed. |
| UNKNOWN | The execution outcome cannot be established. |

### 5.3 Verification status

Verification has its own independent status:

| Verification status | Meaning |
|---|---|
| NOT_VERIFIED | Independent verification has not been performed. |
| VERIFIED | The result has been independently verified. |
| FAILED | Verification failed. |
| INCONCLUSIVE | Verification did not establish a definitive outcome. |

**Important design distinction: successful execution does not imply verified correctness.**

For example, an Agent returning a non-empty response after invoking a repository tool can establish that the execution attempt succeeded.

It does not automatically establish that every requested result is correct.

Independent verification must be represented explicitly.

### 5.4 EvidenceRecord

EvidenceRecord provides a structured mechanism for associating evidence with execution results.

An evidence record includes:

- Source.
- Description.
- Value.
- Optional reference.

This provides a foundation for more rigorous verification and auditability.

## 6. Execution history and state consistency

A deliberate architectural decision in Phase 4 is to maintain one canonical source of execution-attempt history.

`ExecutionContext.step_results` stores the structured results of execution attempts.

The context provides methods for:

- Recording a StepResult.
- Retrieving results for a particular step.
- Retrieving the latest result for a particular step.

Attempt numbers are validated to ensure sequential recording.

A separate `execution_history` collection is not maintained.

This avoids duplicated state, inconsistent histories and unnecessary synchronization between multiple representations of the same execution attempts.

## 7. Observability and telemetry

ExecutionTelemetry provides operational visibility into the orchestration process.

### 7.1 LLM request metrics

The telemetry system records:

- Total LLM requests.
- Failed LLM requests.
- LLM latency.
- Component responsible for the request.
- Associated plan step ID.
- Tool-call information where available.

Agent requests are associated with their respective plan step IDs.

This makes it possible to investigate which execution step generated a particular LLM request.

### 7.2 Tool execution metrics

Tool-related metrics include:

- Total tool calls.
- Failed tool calls.
- Repeated tool calls.
- Total tool execution time.
- Tool usage breakdown.

### 7.3 Context metrics

Context-related measurements include the maximum context size observed during execution.

These metrics provide visibility into context consumption and can inform future optimization.

### 7.4 Overall execution metrics

The telemetry summary includes overall execution duration and aggregated request and tool metrics.

### 7.5 Telemetry reliability

Telemetry is designed not to become a single point of failure for execution.

Telemetry-recording failures are handled on a best-effort basis where implemented.

In particular, Planner and Agent telemetry-recording failures should not replace or obscure the original provider exception.

The Orchestrator finalizes telemetry through its cleanup path, including when planning fails.

## 8. Inventory tool integration

Phase 4 also integrates the recursive workspace inventory capability into the registered repository tool infrastructure.

The `inventory_workspace` tool:

- Recursively inventories the workspace.
- Does not follow symbolic links.
- Excludes configured generated directories.
- Excludes configured sensitive files.
- Returns file and directory paths.
- Reports discovered counts.
- Reports symlinks.
- Reports traversal errors.
- Supports bounded result sizes.

The result distinguishes between incomplete traversal and a truncated listing.

These are different conditions:

- `complete` indicates whether traversal encountered filesystem errors.
- `truncated` indicates whether entries were omitted because of the configured listing limit.
- `error_count` reports the number of encountered errors.
- `errors_truncated` indicates whether the retained error details are fewer than the total errors encountered.

Error details are bounded to prevent excessive output.

## 9. Testing and validation

The Phase 4 implementation has undergone unit, integration and end-to-end testing.

### 9.1 Automated regression results

Latest full-suite result:

| Metric | Result |
|---|---:|
| Passed | 281 |
| Failed | 0 |
| Skipped | 4 |
| Execution time | 1.90 seconds |

The four skipped tests are symlink-related tests that could not execute in the current Windows environment.

They should be exercised in a suitable Linux CI environment.

### 9.2 Targeted integration tests

The combined Agent, telemetry and Orchestrator test run produced:

- 77 passed.
- 0 failed.

The dedicated Orchestrator test run produced:

- 29 passed.
- 0 failed.

### 9.3 Real-world smoke test

Vastukaar was executed against a dedicated smoke workspace with the request:

"Inventory this workspace recursively."

The execution completed successfully.

Reported inventory:

| Metric | Result |
|---|---:|
| Files | 6 |
| Subdirectories excluding root | 5 |
| Directories including root | 6 |
| Total entries including root | 12 |
| Symlinks | 0 |
| Filesystem errors | 0 |
| Truncated listing | No |

Reported telemetry:

| Metric | Result |
|---|---:|
| Total duration | 2.64 seconds |
| LLM requests | 3 |
| Failed LLM requests | 0 |
| Tool calls | 1 |
| Failed tool calls | 0 |
| Maximum context size | 7,232 bytes |

### 9.4 Independent filesystem verification

The smoke-test inventory was independently compared against the actual filesystem using PowerShell.

The initial raw filesystem count was higher because it included:

- `tests/__pycache__/`
- `tests/__pycache__/test_agent.cpython-311-pytest-9.2.0.pyc`

These entries are intentionally excluded by the repository inventory implementation.

After applying the documented exclusion policy, the independent counts matched Vastukaar's output:

- 6 files.
- 5 subdirectories.
- 6 directories including the root.
- 12 total entries including the root.

The smoke-test inventory was therefore independently verified.

## 10. Known limitations and future improvements

The following limitations remain relevant:

1. **Independent verification:** Successful execution is not equivalent to independent verification. Verification workflows can be expanded in future phases.
2. **Automatic retries:** Failed steps are not automatically retried in the current execution design.
3. **Symlink testing:** Four symlink-related tests were skipped on Windows and should be executed in Linux CI.
4. **Telemetry resilience:** Telemetry recording is best-effort, so telemetry failures may result in incomplete observability without invalidating the underlying execution.
5. **Execution budgets:** The current budget limits Agent calls; more sophisticated resource-aware budgeting can be considered later.
6. **Inventory limits:** Inventory output and retained error details are bounded by design. Consumers must inspect the completeness and truncation metadata rather than assuming every result is exhaustive.

These are documented limitations and potential future improvements, not claims that the current implementation already provides those capabilities.

## 11. Phase 4 completion criteria

Phase 4 is considered complete when the following conditions are satisfied:

- [x] Structured planning and plan validation.
- [x] Dependency-aware execution management.
- [x] Centralized execution context.
- [x] Structured execution-attempt recording.
- [x] Distinction between execution and verification.
- [x] Orchestration success and failure handling.
- [x] Execution-call budget enforcement.
- [x] Step-level Agent telemetry.
- [x] Telemetry finalization and best-effort recording.
- [x] Repository inventory tool integration.
- [x] Full automated regression suite passing.
- [x] Real-world workspace inventory smoke test.
- [x] Independent filesystem comparison.
- [ ] Phase 4 documentation committed to the repository.

## 12. Conclusion

Phase 4 establishes the orchestration and observability foundation of Vastukaar.

The system can now transform a user request into a structured plan, execute tasks according to dependencies, maintain structured execution outcomes, handle failures, enforce execution budgets and report operational telemetry.

Equally importantly, it distinguishes successful execution from independently verified correctness.

The resulting architecture provides a foundation for further development of autonomous software engineering capabilities while retaining explicit execution state, bounded resource consumption and observable behavior.