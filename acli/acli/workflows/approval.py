"""Durable human approval wait; this workflow never executes the action."""

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from acli.workflows.schemas import ApprovalDecisionSignal, ApprovalWorkflowInput

APPROVAL_TASK_QUEUE = "acli-approval-decisions"
_FINAL_STATUSES = frozenset({"approved", "rejected", "expired", "cancelled"})


def workflow_id_for_approval(input: ApprovalWorkflowInput) -> str:
    return (
        f"acli:approval:{input.organization_id}:{input.approval_id}:action-v{input.action_version}"
    )


@workflow.defn(name="ApprovalWorkflow")
class ApprovalWorkflow:
    """Wait durably for an authorized human decision bound to one version."""

    def __init__(self) -> None:
        self._status = "pending"
        self._action_version = 0

    @workflow.signal
    async def decision(self, signal: ApprovalDecisionSignal) -> None:
        if signal.action_version == self._action_version and signal.status in _FINAL_STATUSES:
            self._status = signal.status

    @workflow.run
    async def run(self, input: ApprovalWorkflowInput) -> str:
        self._status = input.status
        self._action_version = input.action_version
        if self._status == "pending":
            await workflow.wait_condition(lambda: self._status in _FINAL_STATUSES)
        return self._status
