from pathlib import Path  # Filesystem path traversal & suffix inspection
import re  # Regex for extracting symbols in generic non-AST languages

from app.auditor.antipatterns import check_cpp_antipatterns, check_python_antipatterns  # Language-specific anti-patterns
from app.auditor.base import FindingItem  # Finding dataclass
from app.auditor.memory_rules import check_cpp_memory_leaks  # C++ heap leak rules
from app.auditor.race_rules import check_cpp_race_conditions, check_python_race_conditions  # Concurrency rules
from app.auditor.universal_rules import check_universal_rules  # Polyglot security, syntax & minor rules
from app.parser.base import ParsedFile, ParsedSymbol, slice_lines  # Shared parser containers
from app.parser.cpp_parser import parse_cpp_file  # Tree-sitter C/C++ parser
from app.parser.python_parser import parse_python_file  # Native Python AST parser

# Directories skipped during repository traversal to avoid scanning vendor/build artifacts
IGNORE_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    ".audit_cache",
    ".pytest_cache",
}
PYTHON_EXTS = {".py", ".pyw"}  # Python file extensions
CPP_EXTS = {".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh", ".hxx"}  # C/C++ source & header extensions
# Binary extensions excluded from text parsing
BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".pdf", ".zip", ".tar", ".gz", ".exe", ".dll", ".so", ".dylib",
    ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".wav",
    ".db", ".sqlite", ".faiss", ".pyc", ".o", ".obj", ".class",
}

# Maps common non-AST extensions to readable language names
_EXT_TO_LANG = {
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".cs": "csharp",
    ".php": "php",
    ".rb": "ruby",
    ".kt": "kotlin",
    ".swift": "swift",
    ".sql": "sql",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "css",
    ".sh": "shell",
    ".ps1": "powershell",
    ".md": "markdown",
    ".toml": "toml",
    ".xml": "xml",
}

# Heuristic pattern to extract function/class declarations in generic languages for RAG chunking
_GENERIC_FN_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?(?:function|def|fn|func|class|interface|struct|public|private|protected)\s+([A-Za-z_][A-Za-z0-9_]*)"
)

_SEVERITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}  # Sort order for UI findings list


def detect_language(file_path: str) -> str | None:
    """Identify source language from file extension, returning None for binary assets."""
    ext = Path(file_path).suffix.lower()
    if ext in BINARY_EXTS:
        return None
    if ext in PYTHON_EXTS:
        return "python"
    if ext in CPP_EXTS:
        return "cpp"
    if ext in _EXT_TO_LANG:
        return _EXT_TO_LANG[ext]
    return ext.lstrip(".") or "text"  # Accept any other non-binary text/code file


def _parse_generic_text_file(file_path: str, source: str, language: str) -> ParsedFile:
    """Extract line-window symbols for non-Python/non-C++ files so FAISS RAG works across all languages."""
    lines = source.splitlines()
    symbols: list[ParsedSymbol] = []
    for idx, line in enumerate(lines, start=1):
        match = _GENERIC_FN_RE.match(line)
        if match:
            end_line = min(len(lines), idx + 35)
            symbols.append(
                ParsedSymbol(
                    name=match.group(1),
                    kind="symbol",
                    file_path=file_path,
                    language=language,
                    start_line=idx,
                    end_line=end_line,
                    code=slice_lines(lines, idx, end_line),
                )
            )
    return ParsedFile(
        file_path=file_path,
        language=language,
        source=source,
        lines=lines,
        symbols=symbols,
        parse_errors=[],
        raw_tree=None,
    )


def parse_single_source(file_path: str, source: str) -> ParsedFile | None:
    """Route a single source string to the appropriate AST or generic parser."""
    lang = detect_language(file_path)
    if lang is None:
        return None
    if lang == "python":
        return parse_python_file(file_path, source)
    if lang == "cpp":
        return parse_cpp_file(file_path, source)
    return _parse_generic_text_file(file_path, source, lang)


def audit_parsed_file(parsed: ParsedFile) -> list[FindingItem]:
    """Run all applicable AST and universal rules against one ParsedFile."""
    items: list[FindingItem] = []
    if parsed.language == "python":
        items.extend(check_python_race_conditions(parsed))
        items.extend(check_python_antipatterns(parsed))
    elif parsed.language == "cpp":
        items.extend(check_cpp_memory_leaks(parsed))
        items.extend(check_cpp_race_conditions(parsed))
        items.extend(check_cpp_antipatterns(parsed))

    items.extend(check_universal_rules(parsed))  # Always run polyglot syntax, security & minor checks
    items.sort(key=lambda f: (_SEVERITY_RANK.get(f.severity, 9), f.file_path, f.line_start))
    return items


def audit_in_memory_files(
    files: list[tuple[str, str]],
) -> tuple[list[ParsedFile], list[FindingItem]]:
    """Parse and audit an explicit list of (relative_path, source_text) tuples."""
    parsed_files: list[ParsedFile] = []
    findings: list[FindingItem] = []

    for rel_path, source in files:
        if "\x00" in source:  # Guard against binary files disguised with text extensions
            continue
        parsed = parse_single_source(rel_path, source)
        if parsed is None:
            continue
        parsed_files.append(parsed)
        findings.extend(audit_parsed_file(parsed))

    findings.sort(key=lambda f: (_SEVERITY_RANK.get(f.severity, 9), f.file_path, f.line_start))
    return parsed_files, findings


def audit_repository(repo_root: Path) -> tuple[list[ParsedFile], list[FindingItem]]:
    """Walk a repository directory, parse all text/code files, and collect findings."""
    file_entries: list[tuple[str, str]] = []

    for path in sorted(repo_root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in IGNORE_DIRS for part in path.parts):  # Skip ignored directories
            continue

        rel_path = path.relative_to(repo_root).as_posix()
        if detect_language(rel_path) is None:  # Skip binaries
            continue

        try:
            if path.stat().st_size > 1_000_000:  # Skip huge files > 1MB
                continue
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        file_entries.append((rel_path, source))

    return audit_in_memory_files(file_entries)
