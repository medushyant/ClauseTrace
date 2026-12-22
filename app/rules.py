"""Trusted comparison policy. Never interpolate user or document text into these rules."""

from .schemas import Topic

VERSION = "2.1.0"
TIME = ("termination", "payment", "confidentiality")
RULES = {
    Topic.payment: "Keep invoice receipt, issue and delivery distinct. Preserve payer and conditions. A due date does not imply a payment method or bank.",
    Topic.termination: "Separate without-cause notice from breach, default and cure. Preserve the party and written notice requirement. Different applicable periods require review.",
    Topic.renewal: "Automatic renewal, opt-out, mutual written extension, expiry and deletion are distinct. Silence binding parties for a further term may indicate continuation. Insurance, annual fees, warranty and support periods alone are not contract renewal.",
    Topic.confidentiality: "Preserve duration and survival trigger. Expiry and termination differ. A survival period does not itself renew the contract.",
    Topic.assignment: "Keep party, written consent, exceptions and polarity. A prohibition without consent means consent is required. It is not an unconditional permission or ban.",
    Topic.liability: "Preserve currency, amount and scope. Aggregate and per-claim caps differ. An unlimited obligation is distinct from a missing cap.",
}

COMMON = """Read v1 as original and v2 as revised. Check each separately, using only cited evidence.
Calendar days, unspecified days and business days differ. Working days mean business days.
Preserve conditions, negations, parties and units. Never infer an unstated fact.
A requested target is never evidence of an observed value. A search miss cannot prove deletion.
Only a match on every requested field qualifies as implemented. A numeric change is partial only
strictly between the old value and target with other constraints unchanged. Overshoot is not partial.
Conflicting or ambiguous terms require review. Never resolve a conflict by choosing one side."""


def instructions(scope=None):
    selected = set(scope or RULES)
    return "\n".join(
        [f"ClauseTrace policy {VERSION}", COMMON]
        + [f"{topic.value}: {rule}" for topic, rule in RULES.items() if topic in selected]
    )


def strictly_between(old, observed, target):
    return min(old, target) < observed < max(old, target)
