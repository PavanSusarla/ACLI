"""Durable Temporal lifecycle coordinator for one work item."""

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from acli.workflows.schemas import WorkItemLifecycleInput, WorkItemStatusSignal

WORK_ITEM_TASK_QUEUE = "acli-work-item-lifecycle"
_TERMINAL_STATUSES = frozenset({"CLOSED", "CANCELLED", "DUPLICATE"})


def workflow_id_for_work_item(input: WorkItemLifecycleInput) -> str:
    return f"acli:work-item:{input.organization_id}:{input.work_item_id}:lifecycle-v1"


@workflow.defn(name="WorkItemLifecycleWorkflow")
class WorkItemLifecycleWorkflow:
    """Keep the durable Temporal execution aligned with versioned DB status.

    The workflow contains no database, queue, or external-service calls.
    Deadlines and approval waits are attached to tenant policy once those
    policies and targets are approved for a pilot organization.
    """

    def __init__(self) -> None:
        self._status = "NEW"
        self._row_version = 0

    @workflow.signal
    async def status_changed(self, signal: WorkItemStatusSignal) -> None:
        if signal.row_version > self._row_version:
            self._status = signal.status
            self._row_version = signal.row_version

    @workflow.run
    async def run(self, input: WorkItemLifecycleInput) -> str:
        self._status = input.status
        self._row_version = input.row_version
        await workflow.wait_condition(lambda: self._status in _TERMINAL_STATUSES)
        return self._status
