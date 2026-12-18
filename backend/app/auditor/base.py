from dataclasses import dataclass  # Standard dataclass decorator for rule findings


@dataclass
class FindingItem:
    """Normalized static analysis finding produced by AST rule checkers."""

    file_path: str  # Relative file path where the issue was found
    line_start: int  # 1-indexed start line of the flagged construct
    line_end: int  # 1-indexed end line of the flagged construct
    severity: str  # Priority level: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW"
    category: str  # Domain group: "Memory Leak" | "Race Condition" | "Anti-Pattern" | "Security" | etc.
    rule_id: str  # Short deterministic rule identifier (e.g. MEM002, PY001)
    message: str  # Clear description of the bug and remediation hint
    code_snippet: str  # Surrounding source lines shown in the UI and sent to AI
