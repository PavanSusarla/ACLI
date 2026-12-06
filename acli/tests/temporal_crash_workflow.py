"""Short-timeout workflow used to verify process-loss activity recovery."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from acli.workflows.activities import analyze_communication_activity, preprocess_communication
    from acli.workflows.schemas import CommunicationWorkflowInput, PreprocessResult


@workflow.defn(name="ACLICrashRecoveryAcceptanceWorkflow")
class CrashRecoveryAcceptanceWorkflow:
    @workflow.run
    async def run(self, input: CommunicationWorkflowInput) -> PreprocessResult:
        preprocessed = await workflow.execute_activity(
            preprocess_communication,
            input,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(maximum_attempts=3),
        )
        analysis = await workflow.execute_activity(
            analyze_communication_activity,
            input,
            start_to_close_timeout=timedelta(seconds=3),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=1),
                maximum_interval=timedelta(seconds=1),
                maximum_attempts=4,
            ),
        )
        return PreprocessResult(
            communication_id=preprocessed.communication_id,
            status=preprocessed.status,
            normalized_characters=preprocessed.normalized_characters,
            intelligence_status=analysis["status"],
            work_item_ids=tuple(analysis["work_item_ids"]),
            review_reasons=tuple(analysis["review_reasons"]),
        )
