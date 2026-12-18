import json  # Validates JSON files for syntax errors
import re  # Regex patterns for polyglot security & hygiene rules
from pathlib import Path  # Extracts file extension cleanly

from app.auditor.base import FindingItem  # Normalized finding output model
from app.parser.base import ParsedFile, slice_lines  # Parsed file & line extraction helper

# Detects hardcoded API keys, tokens, passwords, or well-known key prefixes (gsk_, sk-, AKIA)
_SECRET_RE = re.compile(
    r"""(?ix)
    (?:api[_-]?key|secret|token|password|passwd)\s*[:=]\s*["']([A-Za-z0-9_\-]{12,})["']
    | \b(gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b
    """
)
_EVAL_RE = re.compile(r"\b(eval|exec)\s*\(")  # Dynamic code execution calls
_XSS_RE = re.compile(r"(\.innerHTML\s*=|dangerouslySetInnerHTML)")  # Unsafe DOM HTML sinks
# SQL queries built with `+`, Python f-strings, or JS `${...}` template interpolation
_SQL_CONCAT_RE = re.compile(
    r"""(?ix)(?:SELECT|INSERT|UPDATE|DELETE)\b[^;\n]{0,80}(?:\+\s*[A-Za-z_]|f["']|\$\{)"""
)
_EMPTY_CATCH_RE = re.compile(r"catch\s*\([^)]*\)\s*\{\s*\}")  # Empty catch blocks across C-family languages
_JS_DEBUG_RE = re.compile(r"\b(console\.log\s*\(|debugger\b)")  # Leftover JS/TS debugging statements
_JS_VAR_RE = re.compile(r"^\s*var\s+[A-Za-z_$]")  # Legacy function-scoped `var` declarations
_TODO_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")  # Unresolved developer markers

_JS_TS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}  # JavaScript & TypeScript extensions


def check_universal_rules(parsed: ParsedFile) -> list[FindingItem]:
    """Check syntax errors, security risks, and minor/major mistakes across any file type."""
    findings: list[FindingItem] = []
    ext = Path(parsed.file_path).suffix.lower()

    # 1. Surface parser syntax errors as CRITICAL findings for Python & C/C++
    if parsed.parse_errors:
        for err in parsed.parse_errors[:5]:
            m = re.search(r"line\s+(\d+)", err)  # Extract line number from parser error text
            lineno = int(m.group(1)) if m else 1
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=lineno,
                    line_end=lineno,
                    severity="CRITICAL",
                    category="Syntax Error",
                    rule_id="SYN001",
                    message=err,
                    code_snippet=slice_lines(parsed.lines, max(1, lineno - 2), lineno + 2),
                )
            )

    # 2. Strict JSON syntax validation
    if ext == ".json":
        try:
            json.loads(parsed.source)
        except json.JSONDecodeError as exc:
            lineno = exc.lineno or 1
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=lineno,
                    line_end=lineno,
                    severity="CRITICAL",
                    category="Syntax Error",
                    rule_id="JSON001",
                    message=f"Invalid JSON syntax: {exc.msg} (line {lineno}, col {exc.colno}).",
                    code_snippet=slice_lines(parsed.lines, max(1, lineno - 2), lineno + 2),
                )
            )

    # 3. Line-level security, major, and minor hygiene checks
    for idx, line in enumerate(parsed.lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue

        # SEC001: Hardcoded secrets (skip .env.example template files)
        if _SECRET_RE.search(line) and "example" not in parsed.file_path.lower():
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=idx,
                    line_end=idx,
                    severity="CRITICAL",
                    category="Security",
                    rule_id="SEC001",
                    message="Potential hardcoded secret or API key detected. Move credentials into environment variables.",
                    code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                )
            )

        if ext not in {".md", ".txt"}:  # Skip prose/documentation files for code-specific rules
            # SEC002: eval() / exec() injection risks
            if _EVAL_RE.search(line) and not stripped.startswith(("#", "//", "*")):
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=idx,
                        line_end=idx,
                        severity="HIGH",
                        category="Security",
                        rule_id="SEC002",
                        message="Dynamic code execution (`eval`/`exec`) creates code-injection risk; replace with safe parsing.",
                        code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                    )
                )

            # JS001: DOM XSS sinks in JS/TS/HTML
            if ext in _JS_TS_EXTS or ext in {".html", ".htm"}:
                if _XSS_RE.search(line):
                    findings.append(
                        FindingItem(
                            file_path=parsed.file_path,
                            line_start=idx,
                            line_end=idx,
                            severity="HIGH",
                            category="Security",
                            rule_id="JS001",
                            message="Direct DOM HTML injection (`innerHTML` / `dangerouslySetInnerHTML`) risks XSS.",
                            code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                        )
                    )

            # SEC003: SQL string interpolation / concatenation
            if _SQL_CONCAT_RE.search(line):
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=idx,
                        line_end=idx,
                        severity="HIGH",
                        category="Security",
                        rule_id="SEC003",
                        message="Possible SQL string interpolation/concatenation; use parameterized queries.",
                        code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                    )
                )

            # JS002 & JS003: Minor JS/TS hygiene issues
            if ext in _JS_TS_EXTS:
                if _JS_DEBUG_RE.search(line) and not stripped.startswith("//"):
                    findings.append(
                        FindingItem(
                            file_path=parsed.file_path,
                            line_start=idx,
                            line_end=idx,
                            severity="LOW",
                            category="Minor Mistake",
                            rule_id="JS002",
                            message="Debug statement (`console.log` / `debugger`) left in code.",
                            code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                        )
                    )
                if _JS_VAR_RE.search(line):
                    findings.append(
                        FindingItem(
                            file_path=parsed.file_path,
                            line_start=idx,
                            line_end=idx,
                            severity="LOW",
                            category="Minor Mistake",
                            rule_id="JS003",
                            message="Prefer `const` or `let` over function-scoped `var`.",
                            code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                        )
                    )

        # GEN002: Unresolved TODO / FIXME markers
        if _TODO_RE.search(line):
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=idx,
                    line_end=idx,
                    severity="LOW",
                    category="Minor Mistake",
                    rule_id="GEN002",
                    message="Unresolved `TODO`/`FIXME` marker found.",
                    code_snippet=slice_lines(parsed.lines, max(1, idx - 1), idx + 1),
                )
            )

    # 4. Multi-line empty catch block check (Java, JS/TS, C++, C#)
    for match in _EMPTY_CATCH_RE.finditer(parsed.source):
        lineno = parsed.source[: match.start()].count("\n") + 1
        findings.append(
            FindingItem(
                file_path=parsed.file_path,
                line_start=lineno,
                line_end=lineno + match.group(0).count("\n"),
                severity="MEDIUM",
                category="Anti-Pattern",
                rule_id="GEN001",
                message="Empty `catch` block silently swallows errors; log or handle the exception.",
                code_snippet=slice_lines(parsed.lines, max(1, lineno - 1), lineno + 2),
            )
        )

    return findings
