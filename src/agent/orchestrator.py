
from src.agent.models import (
    OrchestrationResult,
    OrchestrationStatus,
    StepStatus,
)

from src.agent.results import (
    StepResult,
    ExecutionStatus,
    FileChange,
)

from src.agent.planner import Planner
from src.agent.agent import Agent
from src.agent.execution_context import ExecutionContext
from src.agent.execution_manager import ExecutionManager
from src.agent.telemetry import ExecutionTelemetry
from src.verification.runner import VerificationRunner 

from src.verification.comparator import (
    compare_snapshots,
    IncompleteSnapshotError
)

from src.verification.models import VerificationResult, VerificationStatus
from src.verification.snapshotter import WorkspaceSnapshotter


class Orchestrator:
    def __init__(
        self,
        planner: Planner,
        agent: Agent,
        snapshotter: WorkspaceSnapshotter,
        max_agent_calls: int = 20,
        verification_runner: VerificationRunner | None = None,
    ):
        if not isinstance(max_agent_calls, int) or isinstance(max_agent_calls, bool):
            raise TypeError(
                "max_agent_calls must be an integer."
            )

        if max_agent_calls < 1:
            raise ValueError(
                "max_agent_calls must be at least 1."
            )

        self.planner = planner
        self.agent = agent
        self.snapshotter = snapshotter 
        self.max_agent_calls = max_agent_calls
        self.verification_runner = (
            verification_runner if verification_runner is not None 
            else VerificationRunner()
        )


    def run(
        self,
        user_request: str,
        run_tests: bool = False,
    ) -> OrchestrationResult:

        if not isinstance(user_request, str) or not user_request.strip():
            raise ValueError(
                "User request must be a non-empty string."
            )

        if not isinstance(run_tests, bool):
            raise TypeError(
                "run_tests must be a boolean."
            )

        telemetry = ExecutionTelemetry()

        try:
            # Capture the initial workspace state before planning or execution.
            # Snapshot failure must not prevent the requested task from running.
            baseline_snapshot = None
            baseline_snapshot_error = None

            try:
                baseline_snapshot = self.snapshotter.create_snapshot()

            except Exception as exc:
                baseline_snapshot_error = (
                    f"{type(exc).__name__}: {exc}"
                )

            # 1. Generate a structured task plan.
            plan = self.planner.create_plan(
                user_request,
                telemetry=telemetry,
            )

            # 2. Create fresh execution state.
            execution_manager = ExecutionManager(plan)

            context = ExecutionContext(
                user_request=user_request,
                plan=plan,
            )

            agent_calls = 0

            # 3. Execute eligible steps until a terminal state
            #    or the agent-call budget is exhausted.
            while True:

                ready_steps = execution_manager.get_ready_steps()

                if not ready_steps:
                    pending_steps = [
                        step for step in plan.steps
                        if step.status == StepStatus.PENDING
                    ]

                    if pending_steps:
                        status = OrchestrationStatus.STALLED
                        message = (
                            "Execution stalled: Pending steps remain, "
                            "but no steps are currently eligible."
                        )
                    else:
                        status, message = self._determine_final_status(plan)

                    break

                if agent_calls >= self.max_agent_calls:
                    status = OrchestrationStatus.BUDGET_EXHAUSTED
                    message = (
                        f"Execution stopped after reaching the maximum of "
                        f"{self.max_agent_calls} agent calls."
                    )
                    break

                # Execute one ready step at a time.
                step = ready_steps[0]

                execution_manager.start_step(step.id)
                context.current_step_id = step.id

                # Determine the attempt number for this particular step.
                attempt_number = (
                    len(context.get_step_results(step.id)) + 1
                )

                # Construct a prompt using previously accumulated context.
                step_prompt = self._build_step_prompt(
                    context=context,
                    step=step,
                )

                # Collect file changes made during this execution attempt.
                file_changes: list[FileChange] = []

                # Assume tracking is complete unless event collection fails.
                file_change_tracking_complete = True

                def collect_file_change(change: FileChange) -> None:
                    nonlocal file_change_tracking_complete

                    try:
                        if not isinstance(change, FileChange):
                            raise TypeError(
                                "change must be a FileChange instance."
                            )

                        file_changes.append(change)

                    except Exception:
                        file_change_tracking_complete = False
                        raise

                agent_calls += 1

                try:
                    agent_response = self.agent.run(
                        step_prompt,
                        telemetry=telemetry,
                        step_id=context.current_step_id,
                        on_file_change=collect_file_change,
                    )

                except Exception as exc:
                    error_message = (
                        f"Agent execution failed: "
                        f"{type(exc).__name__}: {exc}"
                    )

                    # Record the failed execution attempt.
                    result = StepResult(
                        step_id=step.id,
                        attempt_number=attempt_number,
                        execution_status=ExecutionStatus.FAILED,
                        verification_status=VerificationStatus.NOT_VERIFIED,
                        message=error_message,
                        error=error_message,
                        file_changes=file_changes,
                        file_change_tracking_complete=(
                            file_change_tracking_complete
                        ),
                    )

                    context.record_step_result(result)

                    execution_manager.fail_step(step.id)
                    context.current_step_id = None

                    continue

                # A usable response is required to complete this step.
                if (
                    not isinstance(agent_response, str)
                    or not agent_response.strip()
                ):
                    error_message = (
                        "Agent returned an empty or invalid response."
                    )

                    result = StepResult(
                        step_id=step.id,
                        attempt_number=attempt_number,
                        execution_status=ExecutionStatus.FAILED,
                        verification_status=VerificationStatus.NOT_VERIFIED,
                        message=error_message,
                        error=error_message,
                        file_changes=file_changes,
                        file_change_tracking_complete=(
                            file_change_tracking_complete
                        ),
                    )

                    context.record_step_result(result)

                    execution_manager.fail_step(step.id)
                    context.current_step_id = None

                    continue

                # Record the successful Agent invocation.
                # Verification is deliberately still pending.
                result = StepResult(
                    step_id=step.id,
                    attempt_number=attempt_number,
                    execution_status=ExecutionStatus.SUCCEEDED,
                    verification_status=VerificationStatus.NOT_VERIFIED,
                    agent_response=agent_response,
                    message="Agent returned a non-empty response.",
                    file_changes=file_changes,
                    file_change_tracking_complete=(
                        file_change_tracking_complete
                    ),
                )

                context.record_step_result(result)

                # Preserve the existing plan lifecycle behaviour.
                execution_manager.complete_step(step.id)

                context.current_step_id = None

            # 4. Determine whether independent verification is required.
            snapshot_error = baseline_snapshot_error

            snapshot_error_reason = (
                "baseline_snapshot_failed"
                if baseline_snapshot_error is not None
                else None
            )

            diff = None

            # Only compare snapshots if the baseline was captured successfully.
            if snapshot_error is None:
                try:
                    final_snapshot = self.snapshotter.create_snapshot()

                    diff = compare_snapshots(
                        baseline=baseline_snapshot,
                        final=final_snapshot,
                    )

                except IncompleteSnapshotError as exc:
                    snapshot_error = str(exc)
                    snapshot_error_reason = (
                        "incomplete_workspace_snapshot"
                    )

                except Exception as exc:
                    snapshot_error = (
                        f"{type(exc).__name__}: {exc}"
                    )
                    snapshot_error_reason = (
                        "workspace_comparison_failed"
                    )

            # 5. Handle snapshot failures.
            if snapshot_error is not None:

                if run_tests:
                    # An explicit test request overrides snapshot-based
                    # test selection.
                    runner_result = self.verification_runner.run(
                        self.snapshotter.workspace_root
                    )

                    combined_errors = (
                        tuple(runner_result.errors) + (snapshot_error,)
                    )

                    verification_result = VerificationResult(
                        status=runner_result.status,
                        required=True,
                        reason=runner_result.reason,
                        diff=None,
                        message=(
                            f"{runner_result.message} "
                            "However, workspace comparison was inconclusive "
                            f"({snapshot_error_reason}): {snapshot_error}"
                        ),
                        errors=combined_errors,
                        execution=runner_result.execution,
                    )

                else:
                    verification_result = VerificationResult(
                        status=VerificationStatus.INCONCLUSIVE,
                        required=True,
                        reason=snapshot_error_reason,
                        message=(
                            "Workspace comparison could not be completed. "
                            "Verification cannot safely be skipped."
                        ),
                        errors=(snapshot_error,),
                    )

            # 6. Handle successful snapshot comparison.
            else:
                source_changes_require_verification = (
                    self._requires_verification(diff)
                )

                verification_required = (
                    run_tests or source_changes_require_verification
                )

                if verification_required:
                    runner_result = self.verification_runner.run(
                        self.snapshotter.workspace_root
                    )

                    verification_result = VerificationResult(
                        status=runner_result.status,
                        required=True,
                        reason=runner_result.reason,
                        diff=diff,
                        message=runner_result.message,
                        errors=runner_result.errors,
                        execution=runner_result.execution,
                    )

                else:
                    verification_result = VerificationResult(
                        status=VerificationStatus.NOT_VERIFIED,
                        required=False,
                        reason="no_python_source_changes",
                        diff=diff,
                        message=(
                            "No Python source files changed. "
                            "Independent verification is not required "
                            "under the current default policy."
                        ),
                    )

        finally:
            telemetry.finish()

        return OrchestrationResult(
            goal=plan.goal,
            status=status,
            plan=plan,
            step_results=list(context.step_results),
            message=message,
            telemetry_summary=telemetry.summary(),
            verification_result=verification_result,
        )


    @staticmethod
    def _build_step_prompt(
        context: ExecutionContext,
        step,
    ) -> str:

        # Build history from structured StepResult records.
        history_entries = []

        for result in context.step_results:
            history_entry = (
                f"- Step {result.step_id}, "
                f"attempt {result.attempt_number}: "
                f"execution={result.execution_status.value}, "
                f"verification={result.verification_status.value}"
            )

            if result.agent_response:
                history_entry += (
                    f"\n  Agent response: {result.agent_response}"
                )

            if result.error:
                history_entry += (
                    f"\n  Error: {result.error}"
                )

            if result.message:
                history_entry += (
                    f"\n  Message: {result.message}"
                )

            history_entries.append(history_entry)

        history = "\n".join(history_entries)

        if not history:
            history = "No previous execution attempts."

        return f"""
        You are executing one step of a larger software engineering task.

        Original user request:
        {context.user_request}

        Overall plan goal:
        {context.plan.goal}

        Current step:
        Step {step.id}: {step.description}

        Previous execution attempts:
        {history}

        Instructions:
        1. Focus on completing the current step.
        2. Treat the original user request as the authoritative
           source of requirements for the overall task.
        3. Preserve every explicitly requested deliverable
           across execution steps.
        4. Use repository tools when repository information
           is needed.
        5. Base conclusions on actual tool results.
        6. Do not claim that an action succeeded unless you
           have evidence.
        7. Clearly report what you inspected, changed,
           or discovered.
        8. Report errors and limitations honestly.
        9. Do not attempt to execute unrelated plan steps.
        10. Before producing a final report, check that every
            explicitly requested metric and deliverable is
            included.
        11. Distinguish tool-reported completeness from
            independent verification. A successful tool
            operation does not automatically establish
            independent verification.

        Return a clear report of your work on the current step.
        """

    @staticmethod
    def _determine_final_status(plan):
        completed = [
            step for step in plan.steps
            if step.status == StepStatus.COMPLETED
        ]

        failed_or_blocked = [
            step for step in plan.steps
            if step.status in (
                StepStatus.FAILED,
                StepStatus.BLOCKED,
            )
        ]

        if len(completed) == len(plan.steps):
            return (
                OrchestrationStatus.COMPLETED,
                "All plan steps were executed successfully. "
                "Independent verification has not yet been performed. "
            )

        if completed and failed_or_blocked:
            return (
                OrchestrationStatus.PARTIAL_FAILURE,
                "Some steps completed, but others failed or were blocked.",
            )

        if failed_or_blocked:
            return (
                OrchestrationStatus.FAILED,
                "The task could not be completed. "
            )

        return (
            OrchestrationStatus.STALLED,
            "Execution stopped with unfinished plan steps. ",
        )

    @staticmethod
    def _requires_verification(diff) -> bool:
        changed_paths = (
            diff.created 
            + diff.modified 
            + diff.deleted
        )

        return any(
            path.casefold().endswith(".py")
            for path in changed_paths
        )

    
