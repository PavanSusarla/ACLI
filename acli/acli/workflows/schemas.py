"""Serializable Temporal workflow inputs and activity results."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CommunicationWorkflowInput:
    organization_id: str
    communication_id: str
    pipeline_version: str


@dataclass(frozen=True)
class PreprocessResult:
    communication_id: str
    status: str
    normalized_characters: int
    intelligence_status: str = "not_run"
    work_item_ids: tuple[str, ...] = ()
    review_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkItemLifecycleInput:
    organization_id: str
    work_item_id: str
    status: str
    row_version: int


@dataclass(frozen=True)
class WorkItemStatusSignal:
    status: str
    row_version: int


@dataclass(frozen=True)
class ApprovalWorkflowInput:
    organization_id: str
    approval_id: str
    work_item_id: str
    action_version: int
    status: str


@dataclass(frozen=True)
class ApprovalDecisionSignal:
    action_version: int
    status: str
