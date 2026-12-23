"""Closed review-spend fields shared by GitLab job logs and telemetry."""

REVIEW_SPEND_PREFIX = "[ocr-ci] review-spend"
REVIEW_SPEND_OUTCOMES = ("stopped", "refused")
REVIEW_SPEND_REASONS = (
    "invocation_changed",
    "source_changed",
    "diff_changed",
    "target_changed",
    "authority_changed",
    "policy_rewritten",
    "merged",
    "closed",
)
MAX_REVIEW_SPEND_TOKENS = 2**63 - 1


def valid_review_spend_tokens(tokens: object) -> bool:
    return type(tokens) is int and 0 <= tokens <= MAX_REVIEW_SPEND_TOKENS


def format_review_spend(outcome: str, reason: str, tokens: int | None) -> str:
    """Format the closed outcome and a validated total for a completed job trace."""

    if outcome not in REVIEW_SPEND_OUTCOMES or reason not in REVIEW_SPEND_REASONS:
        raise ValueError("Invalid review spend outcome or reason.")
    value = tokens if valid_review_spend_tokens(tokens) else "unavailable"
    return f"{REVIEW_SPEND_PREFIX} outcome={outcome} reason={reason} tokens={value}"
