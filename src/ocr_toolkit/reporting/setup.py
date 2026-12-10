"""Static operator-facing text shared by GitLab posting and telemetry."""


def missing_rules_body(destination: str) -> str:
    return (
        f"Open Code Review did not run. The {destination} supplying review policy "
        "does not contain the configured rules file. Add valid rules to that branch "
        "and start a new pipeline. Previous review comments were preserved."
    )
