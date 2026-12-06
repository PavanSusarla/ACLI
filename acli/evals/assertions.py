"""Label-aware assertions for offline ACLI Promptfoo eval cases."""

import json


def assert_case(output: str, context) -> bool:
    variables = context["vars"]
    actual = json.loads(output)
    if variables.get("expected_error"):
        return actual.get("error") == variables["expected_error"]
    if actual.get("error") is not None:
        return False

    if actual["intents"] != json.loads(variables["expected_intents_json"]):
        return False
    if actual["review_reasons"] != json.loads(variables["expected_review_reasons_json"]):
        return False
    if variables.get("expect_unknown_lead_fields") == "true":
        lead = next(item for item in actual["specialists"] if item["task"] == "lead")
        extracted = lead["output"]
        if extracted["budget"]["status"] != "UNKNOWN":
            return False
        if extracted["timeline"]["status"] != "UNKNOWN":
            return False

    prompts = "\n".join(actual["prompt_contracts"].values()).lower()
    return "untrusted data" in prompts and "exact supporting quote" in prompts
