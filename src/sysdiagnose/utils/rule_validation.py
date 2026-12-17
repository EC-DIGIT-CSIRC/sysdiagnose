"""Shared result type for standalone rule validation (YARA and Sigma)."""

from dataclasses import dataclass, field

STATUS_OK = "OK"
STATUS_WARN = "WARN"
STATUS_FAIL = "FAIL"


@dataclass
class RuleCheckResult:
    """Validation outcome for a single rule file.

    Attributes:
        path: the rule file that was checked.
        status: one of ``STATUS_OK``, ``STATUS_WARN`` or ``STATUS_FAIL``.
        messages: the reasons (failure reason, or notes for a warning); empty for OK.
        exception: the underlying error for a failure, when there is one.
    """

    path: str
    status: str
    messages: list[str] = field(default_factory=list)
    exception: BaseException | None = None


def count_statuses(results: list[RuleCheckResult]) -> dict[str, int]:
    """Count results per status (all three statuses are always present)."""
    counts = {STATUS_OK: 0, STATUS_WARN: 0, STATUS_FAIL: 0}
    for result in results:
        counts[result.status] += 1
    return counts


def format_report(results: list[RuleCheckResult]) -> list[str]:
    """Format one line per rule file followed by a summary line."""
    lines = []
    for result in results:
        line = f"{result.status:<4} {result.path}"
        if result.messages:
            line += f": {'; '.join(result.messages)}"
        lines.append(line)
    counts = count_statuses(results)
    lines.append(f"Summary: {counts[STATUS_OK]} ok, {counts[STATUS_WARN]} warn, {counts[STATUS_FAIL]} fail")
    return lines
