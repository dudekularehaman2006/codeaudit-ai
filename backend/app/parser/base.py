from dataclasses import dataclass, field  # Dataclasses & default mutable factory helper
from typing import Any  # Generic AST tree reference type


@dataclass
class ParsedSymbol:
    """Represents a function, class, or structural block extracted from an AST."""

    name: str  # Identifier name of the function, class, or struct
    kind: str  # Symbol category: "function", "class", "struct", or "module"
    file_path: str  # Relative POSIX file path inside repository
    language: str  # Language identifier ("python", "cpp", "java", etc.)
    start_line: int  # 1-indexed starting line number
    end_line: int  # 1-indexed ending line number
    code: str  # Exact source code lines spanning start_line..end_line
    metadata: dict[str, Any] = field(default_factory=dict)  # Optional extra AST flags (e.g. is_async)


@dataclass
class ParsedFile:
    """Result of parsing a single source file."""

    file_path: str  # Relative POSIX file path
    language: str  # Detected language tag
    source: str  # Complete raw UTF-8 source text
    lines: list[str]  # Source text split into individual lines
    symbols: list[ParsedSymbol] = field(default_factory=list)  # Extracted AST symbols
    parse_errors: list[str] = field(default_factory=list)  # Syntax or parse errors encountered
    raw_tree: Any = None  # Underlying ast.Module or tree_sitter.Tree object


def slice_lines(lines: list[str], start_line: int, end_line: int) -> str:
    """Return 1-indexed inclusive slice of source lines."""
    start = max(1, start_line)  # Clamp start line to >= 1
    end = min(len(lines), end_line)  # Clamp end line to <= total line count
    return "\n".join(lines[start - 1 : end])  # Convert 1-indexed bounds to 0-indexed slice
