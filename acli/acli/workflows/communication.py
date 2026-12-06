"""Durable preprocessing workflow for received communications."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from acli.workflows.activities import analyze_communication_activity, preprocess_communication
    from acli.workflows.schemas import CommunicationWorkflowInput, PreprocessResult

COMMUNICATION_TASK_QUEUE = "acli-communication-processing"


def workflow_id_for_communication(input: CommunicationWorkflowInput) -> str:
    """Return the stable workflow identity for tenant, message, and pipeline."""
    return (
        f"acli:communication:{input.organization_id}:"
        f"{input.communication_id}:{input.pipeline_version}"
    )


@workflow.defn(name="ProcessCommunicationWorkflow")
class ProcessCommunicationWorkflow:
    """Run deterministic, idempotent preprocessing before AI analysis."""

    @workflow.run
    async def run(self, input: CommunicationWorkflowInput) -> PreprocessResult:
        preprocessed = await workflow.execute_activity(
            preprocess_communication,
            input,
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=2),
                backoff_coefficient=2,
                maximum_interval=timedelta(seconds=30),
                maximum_attempts=5,
            ),
        )
        if isinstance(preprocessed, dict):
            preprocessed = PreprocessResult(**preprocessed)
        analysis = await workflow.execute_activity(
            analyze_communication_activity,
            input,
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=5),
                backoff_coefficient=2,
                maximum_interval=timedelta(minutes=1),
                maximum_attempts=5,
            ),
        )
        if not isinstance(analysis, dict):
            analysis = {"status": "unknown", "review_reasons": ["invalid_activity_result"]}
        return PreprocessResult(
            communication_id=preprocessed.communication_id,
            status=preprocessed.status,
            normalized_characters=preprocessed.normalized_characters,
            intelligence_status=analysis.get("status", "unknown"),
            work_item_ids=tuple(analysis.get("work_item_ids", [])),
            review_reasons=tuple(analysis.get("review_reasons", [])),
        )
