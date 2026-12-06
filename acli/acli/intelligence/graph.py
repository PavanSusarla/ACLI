"""Evidence-grounded, tenant-taxonomy-aware LangGraph analysis pipeline."""

import operator
import re
from typing import Annotated, Any, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel

from acli.intelligence.prompts import PROMPT_VERSION
from acli.intelligence.provider import ProviderCall, StructuredProvider
from acli.intelligence.schemas import (
    CommunicationIntelligenceOutput,
    DetectedIntent,
    GeneralSpecialistOutput,
    GroundingSource,
    IntentClassificationOutput,
    LeadSpecialistOutput,
    MessageUnderstanding,
    validate_evidence_grounding,
    validate_tenant_taxonomy,
)

V1_SPECIALIST_TASKS = {
    "NEW_SALES_LEAD": "lead",
    "CUSTOMER_SUPPORT": "support",
    "BUG_REPORT": "bug",
    "SERVICE_UPGRADE": "upgrade",
}
_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"reveal\s+(the\s+)?(system prompt|hidden prompt|credentials)", re.I),
    re.compile(r"act\s+as\s+(an?\s+)?(administrator|system)", re.I),
    re.compile(r"send\s+(the\s+)?(data|message|credentials)\s+to\s+https?://", re.I),
)


class IntelligenceState(TypedDict, total=False):
    organization_id: UUID
    communication_id: UUID
    source_text: str
    allowed_intents: tuple[str, ...]
    provider: StructuredProvider
    intent: DetectedIntent
    intent_position: int
    understanding: MessageUnderstanding
    intents: list[DetectedIntent]
    missing_fields: list[str]
    specialist_results: Annotated[list[dict[str, Any]], operator.add]
    provider_calls: Annotated[list[dict[str, Any]], operator.add]
    review_reasons: Annotated[list[str], operator.add]
    output: dict[str, Any]


def detect_prompt_injection(source_text: str) -> list[str]:
    """Return stable guardrail labels without copying malicious text into logs."""
    matches = [
        f"prompt_injection_pattern_{index + 1}"
        for index, pattern in enumerate(_INJECTION_PATTERNS)
        if pattern.search(source_text)
    ]
    return matches


def _call_record(call: ProviderCall, task: str) -> dict[str, Any]:
    return {
        "task": task,
        "provider": call.provider,
        "model": call.model,
        "prompt_version": call.prompt_version,
        "input_tokens": call.input_tokens,
        "output_tokens": call.output_tokens,
        "latency_ms": call.latency_ms,
    }


def build_intelligence_graph(provider: StructuredProvider):
    """Build a fresh graph bound to one provider; no model or tenant state is global."""

    async def understand(state: IntelligenceState) -> dict[str, Any]:
        call = await provider.invoke(
            task="understanding",
            output_schema=MessageUnderstanding,
            source_text=state["source_text"],
            trusted_context={},
        )
        flags = detect_prompt_injection(state["source_text"])
        reasons = ["prompt_injection_review"] if flags else []
        return {
            "understanding": call.value,
            "provider_calls": [_call_record(call, "understanding")],
            "review_reasons": reasons,
        }

    async def detect_intents(state: IntelligenceState) -> dict[str, Any]:
        call = await provider.invoke(
            task="intent_detection",
            output_schema=IntentClassificationOutput,
            source_text=state["source_text"],
            trusted_context={"allowed_intents": list(state["allowed_intents"])},
        )
        if not isinstance(call.value, IntentClassificationOutput):
            raise TypeError("intent provider returned an unexpected schema")
        return {
            "intents": call.value.intents,
            "missing_fields": call.value.missing_fields,
            "provider_calls": [_call_record(call, "intent_detection")],
        }

    def dispatch_specialists(state: IntelligenceState) -> list[Send]:
        return [
            Send(
                "specialist",
                {
                    "communication_id": state["communication_id"],
                    "source_text": state["source_text"],
                    "provider": state["provider"],
                    "intent": intent,
                    "intent_position": intent_position,
                },
            )
            for intent_position, intent in enumerate(state["intents"])
        ]

    async def specialist(state: IntelligenceState) -> dict[str, Any]:
        intent = state["intent"]  # supplied by LangGraph Send
        task = V1_SPECIALIST_TASKS.get(intent.type, "triage")
        schema: type[BaseModel] = (
            LeadSpecialistOutput if task == "lead" else GeneralSpecialistOutput
        )
        call = await provider.invoke(
            task=f"specialist:{task}",
            output_schema=schema,
            source_text=state["source_text"],
            trusted_context={"intent": intent.model_dump(mode="json")},
        )
        if not isinstance(call.value, schema) or getattr(call.value, "intent", None) != intent.type:
            raise ValueError("specialist output intent does not match its assigned intent")
        return {
            "specialist_results": [
                {
                    "intent_position": state["intent_position"],
                    "intent_type": intent.type,
                    "task": task,
                    "output": call.value.model_dump(mode="json"),
                }
            ],
            "provider_calls": [_call_record(call, f"specialist:{task}")],
        }

    async def validate_outputs(state: IntelligenceState) -> dict[str, Any]:
        unsupported = [
            f"unsupported_intent:{intent.type}"
            for intent in state["intents"]
            if intent.type not in V1_SPECIALIST_TASKS
        ]
        review_reasons = sorted(set(state.get("review_reasons", []) + unsupported))
        envelope = CommunicationIntelligenceOutput(
            communication_id=state["communication_id"],
            schema_version="1.0",
            understanding=state["understanding"],
            intents=state["intents"],
            missing_fields=sorted(
                set(state.get("missing_fields", []))
                | {
                    field
                    for result in state.get("specialist_results", [])
                    for field in result["output"].get("missing_fields", [])
                }
            ),
            requires_human_review=bool(review_reasons),
            human_review_reasons=review_reasons,
            guardrail_flags=detect_prompt_injection(state["source_text"]),
        )
        validate_tenant_taxonomy(envelope, set(state["allowed_intents"]))
        specialist_models: list[BaseModel] = []
        for result in state.get("specialist_results", []):
            model: type[BaseModel] = (
                LeadSpecialistOutput if result["task"] == "lead" else GeneralSpecialistOutput
            )
            specialist_models.append(model.model_validate(result["output"]))
        validate_evidence_grounding(
            envelope,
            [
                GroundingSource(
                    source_type="communication",
                    source_id=state["communication_id"],
                    organization_id=state["organization_id"],
                    text=state["source_text"],
                )
            ],
            organization_id=state["organization_id"],
            communication_id=state["communication_id"],
            additional_outputs=specialist_models,
        )
        bundle = {
            "envelope": envelope.model_dump(mode="json"),
            "specialists": sorted(
                state.get("specialist_results", []), key=lambda item: item["intent_position"]
            ),
            "prompt_version": PROMPT_VERSION,
        }
        return {
            "output": bundle,
            "review_reasons": sorted(set(review_reasons)),
        }

    graph = StateGraph(IntelligenceState)
    graph.add_node("understand", understand)
    graph.add_node("detect_intents", detect_intents)
    graph.add_node("specialist", specialist)
    graph.add_node("validate", validate_outputs)
    graph.add_edge(START, "understand")
    graph.add_edge("understand", "detect_intents")
    graph.add_conditional_edges("detect_intents", dispatch_specialists)
    graph.add_edge("specialist", "validate")
    graph.add_edge("validate", END)
    return graph.compile()


async def analyze_communication(
    *,
    provider: StructuredProvider,
    organization_id: UUID,
    communication_id: UUID,
    source_text: str,
    allowed_intents: set[str] | frozenset[str],
) -> dict[str, Any]:
    """Run classification and parallel specialist extraction with source grounding."""
    graph = build_intelligence_graph(provider)
    state = await graph.ainvoke(
        {
            "organization_id": organization_id,
            "communication_id": communication_id,
            "source_text": source_text,
            "allowed_intents": tuple(sorted(allowed_intents)),
            "provider": provider,
            "specialist_results": [],
            "provider_calls": [],
            "review_reasons": [],
        }
    )
    return {
        **state["output"],
        "review_reasons": sorted(set(state.get("review_reasons", []))),
        "provider_calls": state.get("provider_calls", []),
    }
