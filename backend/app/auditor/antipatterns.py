import ast  # Python AST module for deterministic Python anti-pattern checks
from app.auditor.base import FindingItem  # Finding output dataclass
from app.parser.base import ParsedFile, slice_lines  # ParsedFile & line slicing helper
from app.parser.cpp_parser import node_text, walk_nodes  # Tree-sitter AST helpers

_UNSAFE_C_FUNCS = {"strcpy", "strcat", "sprintf", "gets"}  # Unbounded C functions prone to buffer overflow
_CPP_HEADER_EXTS = (".h", ".hpp", ".hh", ".hxx")  # Extensions treated as C/C++ header files


def check_python_antipatterns(parsed: ParsedFile) -> list[FindingItem]:
    """Check Python AST for mutable defaults, bare except, == None, and unused imports."""
    if parsed.language != "python" or parsed.raw_tree is None:
        return []

    findings: list[FindingItem] = []
    tree = parsed.raw_tree

    imported: list[tuple[str, int]] = []  # (symbol_name, line_number) imported in module
    used_names: set[str] = set()  # All referenced Name identifiers outside imports

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):  # Record `import os` or `import pkg.sub as alias`
            for alias in node.names:
                bound_name = (alias.asname or alias.name.split(".")[0]).strip()
                imported.append((bound_name, node.lineno))
        elif isinstance(node, ast.ImportFrom):  # Record `from x import y`
            if node.module == "__future__":  # __future__ directives are compiler flags, never "unused"
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound_name = (alias.asname or alias.name).strip()
                imported.append((bound_name, node.lineno))
        elif isinstance(node, ast.Name):  # Track every variable/symbol usage in code
            used_names.add(node.id)

        # PY001: Mutable default arguments (`def f(x=[]):`)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            all_defaults = list(node.args.defaults) + [
                d for d in node.args.kw_defaults if d is not None
            ]
            for default in all_defaults:
                is_mutable_literal = isinstance(default, (ast.List, ast.Dict, ast.Set))
                is_mutable_call = (
                    isinstance(default, ast.Call)
                    and isinstance(default.func, ast.Name)
                    and default.func.id in {"list", "dict", "set"}
                )
                if is_mutable_literal or is_mutable_call:
                    end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
                    findings.append(
                        FindingItem(
                            file_path=parsed.file_path,
                            line_start=node.lineno,
                            line_end=min(end_line, node.lineno + 3),
                            severity="MEDIUM",
                            category="Anti-Pattern",
                            rule_id="PY001",
                            message=(
                                f"Function `{node.name}` uses a mutable default argument, "
                                f"which is shared across calls. Use `None` and initialize inside."
                            ),
                            code_snippet=slice_lines(parsed.lines, node.lineno, end_line),
                        )
                    )
                    break

        # PY002: Bare `except:` without exception class
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=node.lineno,
                    line_end=end_line,
                    severity="MEDIUM",
                    category="Anti-Pattern",
                    rule_id="PY002",
                    message="Bare `except:` catches SystemExit and KeyboardInterrupt. Catch `Exception` or a specific error.",
                    code_snippet=slice_lines(parsed.lines, max(1, node.lineno - 2), end_line),
                )
            )

        # PY003: Identity comparison to None using `==` or `!=` instead of `is` / `is not`
        if isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comp, ast.Constant) and comp.value is None:
                    op_str = "==" if isinstance(op, ast.Eq) else "!="
                    repl = "is None" if isinstance(op, ast.Eq) else "is not None"
                    findings.append(
                        FindingItem(
                            file_path=parsed.file_path,
                            line_start=node.lineno,
                            line_end=node.lineno,
                            severity="LOW",
                            category="Anti-Pattern",
                            rule_id="PY003",
                            message=f"Comparison `{op_str} None` should use identity check `{repl}`.",
                            code_snippet=slice_lines(parsed.lines, max(1, node.lineno - 1), node.lineno + 1),
                        )
                    )

    # PY004: Imported symbols never referenced in the module body
    for name, lineno in imported:
        if name not in used_names:
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=lineno,
                    line_end=lineno,
                    severity="LOW",
                    category="Anti-Pattern",
                    rule_id="PY004",
                    message=f"Imported symbol `{name}` is never used in `{parsed.file_path}`.",
                    code_snippet=slice_lines(parsed.lines, lineno, lineno),
                )
            )

    return findings


def check_cpp_antipatterns(parsed: ParsedFile) -> list[FindingItem]:
    """Check C++ AST for header namespace pollution, unsafe C functions, and C-style casts."""
    if parsed.language != "cpp" or parsed.raw_tree is None:
        return []

    findings: list[FindingItem] = []
    source_bytes = parsed.source.encode("utf-8", errors="replace")
    root = parsed.raw_tree.root_node
    is_header = parsed.file_path.lower().endswith(_CPP_HEADER_EXTS)

    for node in walk_nodes(root):
        # CPP001: `using namespace ...;` inside header files pollutes all includers
        if is_header and node.type == "using_declaration":
            txt = node_text(node, source_bytes)
            if "namespace" in txt:
                line = node.start_point[0] + 1
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=line,
                        line_end=line,
                        severity="MEDIUM",
                        category="Anti-Pattern",
                        rule_id="CPP001",
                        message="Avoid `using namespace` in C++ header files; it pollutes every file that includes it.",
                        code_snippet=slice_lines(parsed.lines, max(1, line - 1), line + 1),
                    )
                )

        # CPP002: Unbounded C string calls (`strcpy`, `strcat`, `sprintf`, `gets`)
        if node.type == "call_expression":
            fn = node.child_by_field_name("function")
            if fn is not None:
                fn_name = node_text(fn, source_bytes).strip().split("::")[-1]
                if fn_name in _UNSAFE_C_FUNCS:
                    line = node.start_point[0] + 1
                    findings.append(
                        FindingItem(
                            file_path=parsed.file_path,
                            line_start=line,
                            line_end=line,
                            severity="HIGH",
                            category="Anti-Pattern",
                            rule_id="CPP002",
                            message=(
                                f"Unsafe C function `{fn_name}` risks buffer overflow; "
                                f"prefer bounded alternatives (`std::string`, `strncpy`, `snprintf`)."
                            ),
                            code_snippet=slice_lines(parsed.lines, max(1, line - 2), line + 2),
                        )
                    )

        # CPP003: C-style casts like `(int)x` instead of `static_cast<int>(x)`
        if node.type == "cast_expression":
            line = node.start_point[0] + 1
            txt = node_text(node, source_bytes)
            findings.append(
                FindingItem(
                    file_path=parsed.file_path,
                    line_start=line,
                    line_end=line,
                    severity="LOW",
                    category="Anti-Pattern",
                    rule_id="CPP003",
                    message=(
                        f"C-style cast `{txt}` bypasses compile-time safety; "
                        f"prefer `static_cast` or `const_cast`."
                    ),
                    code_snippet=slice_lines(parsed.lines, max(1, line - 1), line + 1),
                )
            )

    return findings
