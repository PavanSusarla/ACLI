"""ACLI database models package; imports register all tables with Base.metadata."""

from acli.db.models.approvals import Approval
from acli.db.models.attachments import Attachment
from acli.db.models.communications import Communication
from acli.db.models.conversations import Conversation
from acli.db.models.customers import Customer
from acli.db.models.identities import Identity, OrganizationMembership
from acli.db.models.ingestion_keys import IngestionKey
from acli.db.models.organizations import Organization
from acli.db.models.outbox import OutboxEvent
from acli.db.models.processing_runs import ProcessingRun
from acli.db.models.roles import Role
from acli.db.models.teams import Team, TeamMember
from acli.db.models.users import User
from acli.db.models.work_items import (
    Assignment,
    SLARecord,
    WorkflowExecution,
    WorkItem,
    WorkItemCommunication,
    WorkItemNote,
    WorkItemStatusHistory,
)

__all__ = [
    "Attachment",
    "Communication",
    "Conversation",
    "Customer",
    "Identity",
    "Organization",
    "OrganizationMembership",
    "IngestionKey",
    "OutboxEvent",
    "ProcessingRun",
    "Role",
    "Team",
    "TeamMember",
    "User",
    "Assignment",
    "SLARecord",
    "WorkflowExecution",
    "WorkItem",
    "WorkItemCommunication",
    "WorkItemNote",
    "WorkItemStatusHistory",
    "Approval",
]
