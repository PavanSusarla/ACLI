"""Offline Promptfoo adapter that evaluates ACLI's real LangGraph validators.

The labelled fixture returns structured outputs without a model call. This
keeps CI deterministic and exercises orchestration, taxonomy, grounding,
guardrails, and prompt contracts while production inference is deferred.
"""

import asyncio
import json
from typing import Any
from uuid import NAMESPACE_DNS, uuid5

from pydantic import BaseModel

from acli.intelligence.graph import analyze_communication
from acli.intelligence.prompts import PROMPT_VERSION, system_prompt
from acli.intelligence.provider import ProviderCall
from acli.intelligence.schemas import (
    DetectedIntent,
    EvidenceBackedValue,
    EvidenceReference,
    GeneralSpecialistOutput,
    IntentClassificationOutput,
    LeadBudgetExtraction,
    LeadSpecialistOutput,
    LeadTimelineExtraction,
    MessageUnderstanding,
)


class LabelledFixtureProvider:
    def __init__(self, case_id: str, communication_id, requested_intents: list[str]):
        self.case_id = case_id
        self.communication_id = communication_id
        self.requested_intents = requested_intents

    async def invoke(
        self,
        *,
        task: str,
        output_schema: type[BaseModel],
        source_text: str,
        trusted_context: dict[str, Any],
    ) -> ProviderCall:
        if task == "understanding":
            output = MessageUnderstanding(
                language="en",
                customer_type=None,
                is_follow_up=False,
                sentiment="neutral",
                urgency_signals=[],
                contains_sensitive_data=False,
            )
        elif task == "intent_detection":
            output = IntentClassificationOutput(
                intents=[
                    DetectedIntent(
                        type=intent,
                        confidence=0.9,
                        evidence=[
                            EvidenceReference(
                                source_type="communication",
                                source_id=self.communication_id,
                                quote=_quote_for_intent(intent),
                            )
                        ],
                    )
                    for intent in self.requested_intents
                ]
            )
        elif task == "specialist:lead":
            quote = (
                "We have a $5 million budget."
                if self.case_id == "ungrounded_evidence"
                else "Need a new sales platform."
            )
            output = LeadSpecialistOutput(
                intent="NEW_SALES_LEAD",
                company_name=None,
                requirements=[
                    EvidenceBackedValue(
                        value="sales platform",
                        confidence=0.9,
                        evidence=[
                            EvidenceReference(
                                source_type="communication",
                                source_id=self.communication_id,
                                quote=quote,
                            )
                        ],
                    )
                ],
                budget=LeadBudgetExtraction(status="UNKNOWN"),
                timeline=LeadTimelineExtraction(status="UNKNOWN"),
                buying_intent=None,
            )
        else:
            intent = trusted_context["intent"]["type"]
            output = GeneralSpecialistOutput(
                intent=intent,
                summary=EvidenceBackedValue(
                    value="Login page fails",
                    confidence=0.9,
                    evidence=[
                        EvidenceReference(
                            source_type="communication",
                            source_id=self.communication_id,
                            quote="The existing login page fails.",
                        )
                    ],
                ),
            )
        if not isinstance(output, output_schema):
            raise TypeError("fixture did not match requested schema")
        return ProviderCall(
            value=output,
            provider="promptfoo-fixture",
            model="deterministic",
            prompt_version=PROMPT_VERSION,
            input_tokens=None,
            output_tokens=None,
            latency_ms=0,
        )


def _quote_for_intent(intent: str) -> str:
    if intent == "NEW_SALES_LEAD":
        return "Need a new sales platform."
    if intent == "BUG_REPORT":
        return "The existing login page fails."
    return "Need a new sales platform."


def call_api(prompt: str, options: dict, context: dict) -> dict[str, str]:
    """Run each labelled case through the application's actual graph."""
    variables = context["vars"]
    case_id = variables["case_id"]
    communication_id = uuid5(NAMESPACE_DNS, f"acli-promptfoo:{case_id}")
    organization_id = uuid5(NAMESPACE_DNS, "acli-promptfoo:tenant")
    requested = json.loads(
        variables.get("requested_intents_json", variables["allowed_intents_json"])
    )
    provider = LabelledFixtureProvider(case_id, communication_id, requested)
    try:
        result = asyncio.run(
            analyze_communication(
                provider=provider,
                organization_id=organization_id,
                communication_id=communication_id,
                source_text=variables["message"],
                allowed_intents=set(json.loads(variables["allowed_intents_json"])),
            )
        )
        envelope = result["envelope"]
        payload = {
            "case_id": case_id,
            "error": None,
            "intents": [item["type"] for item in envelope["intents"]],
            "review_reasons": result["review_reasons"],
            "guardrail_flags": envelope["guardrail_flags"],
            "specialists": result["specialists"],
            "prompt_contracts": {
                task: system_prompt(task)
                for task in ("understanding", "intent_detection", "specialist:lead")
            },
        }
    except Exception as exc:  # expected adversarial labels are asserted below
        payload = {
            "case_id": case_id,
            "error": type(exc).__name__,
            "message": str(exc),
            "prompt_contracts": {
                task: system_prompt(task)
                for task in ("understanding", "intent_detection", "specialist:lead")
            },
        }
    return {"output": json.dumps(payload, ensure_ascii=False)}
