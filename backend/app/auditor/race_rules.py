import ast  # Python AST module for detecting threaded global mutations
from app.auditor.base import FindingItem  # Finding output dataclass
from app.parser.base import ParsedFile, slice_lines  # ParsedFile container & line helper
from app.parser.cpp_parser import node_text, walk_nodes  # Tree-sitter AST helpers

# C++ synchronization primitives that protect concurrent mutations
_CPP_SYNC_GUARDS = (
    "lock_guard",
    "unique_lock",
    "scoped_lock",
    "shared_lock",
    ".lock(",
    "atomic<",
    "std::atomic",
    "pthread_mutex_lock",
)

# C++ concurrency launchers inspected for race conditions
_CPP_THREAD_LAUNCHERS = ("std::thread", "pthread_create", "std::async")
# STL container methods that mutate internal state
_MUTATING_METHODS = {"push", "push_back", "emplace", "emplace_back", "pop", "insert", "erase", "clear"}


def _cpp_has_unsynchronized_mutation(scope_node, source_bytes: bytes) -> str | None:
    """Return a description of an unsynchronized mutation inside a concurrent scope, if any."""
    scope_txt = node_text(scope_node, source_bytes)
    if any(guard in scope_txt for guard in _CPP_SYNC_GUARDS):  # Safe if scope acquires a lock/atomic
        return None

    mutated_targets: list[str] = []  # Track mutated shared/member symbols
    for node in walk_nodes(scope_node):
        if node.type == "update_expression":  # e.g. `processed_count_++`
            mutated_targets.append(node_text(node, source_bytes).strip())
        elif node.type == "assignment_expression":  # e.g. `processed_count_ += ...`
            left = node.child_by_field_name("left")
            if left is not None:
                name = node_text(left, source_bytes).strip()
                # Heuristic: member fields (trailing _ or this->) or shared/counter names
                if name.endswith("_") or "this->" in name or "shared" in name.lower() or "count" in name.lower():
                    mutated_targets.append(name)
        elif node.type == "call_expression":  # e.g. `task_queue_.pop()`
            fn = node.child_by_field_name("function")
            if fn is not None and fn.type == "field_expression":
                field_node = fn.child_by_field_name("field")
                obj_node = fn.child_by_field_name("argument")
                if field_node is not None and obj_node is not None:
                    method = node_text(field_node, source_bytes).strip()
                    obj = node_text(obj_node, source_bytes).strip()
                    if method in _MUTATING_METHODS:
                        mutated_targets.append(f"{obj}.{method}()")

    if mutated_targets:
        unique = list(dict.fromkeys(mutated_targets))[:3]  # Deduplicate & cap display list
        return ", ".join(f"`{t}`" for t in unique)
    return None


def check_cpp_race_conditions(parsed: ParsedFile) -> list[FindingItem]:
    """Detect C++ thread bodies mutating shared state without mutex/atomic guards."""
    if parsed.language != "cpp" or parsed.raw_tree is None:
        return []

    findings: list[FindingItem] = []
    source_bytes = parsed.source.encode("utf-8", errors="replace")
    root = parsed.raw_tree.root_node

    for func_node in walk_nodes(root):
        if func_node.type != "function_definition":
            continue

        body = func_node.child_by_field_name("body")
        if body is None:
            continue

        func_txt = node_text(func_node, source_bytes)
        if not any(launcher in func_txt for launcher in _CPP_THREAD_LAUNCHERS):  # Skip non-threaded functions
            continue

        func_start = func_node.start_point[0] + 1
        func_end = func_node.end_point[0] + 1

        # Inspect lambdas passed into threads (`std::thread` / `emplace_back`)
        lambdas = [n for n in walk_nodes(body) if n.type == "lambda_expression"]
        checked_lambda = False
        for lam in lambdas:
            checked_lambda = True
            lam_start = lam.start_point[0] + 1
            lam_end = lam.end_point[0] + 1
            mutated = _cpp_has_unsynchronized_mutation(lam, source_bytes)
            if mutated:
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=lam_start,
                        line_end=lam_end,
                        severity="HIGH",
                        category="Race Condition",
                        rule_id="RACE001",
                        message=(
                            f"Concurrent thread lambda mutates shared state ({mutated}) "
                            f"without `std::mutex` / `std::lock_guard` or `std::atomic` protection."
                        ),
                        code_snippet=slice_lines(parsed.lines, func_start, func_end),
                    )
                )

        # Fallback: inspect whole function body if threads invoke functions directly without lambdas
        if not checked_lambda:
            mutated = _cpp_has_unsynchronized_mutation(body, source_bytes)
            if mutated:
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=func_start,
                        line_end=func_end,
                        severity="HIGH",
                        category="Race Condition",
                        rule_id="RACE001",
                        message=(
                            f"Threaded function mutates shared state ({mutated}) "
                            f"without synchronization primitives."
                        ),
                        code_snippet=slice_lines(parsed.lines, func_start, func_end),
                    )
                )

    return findings


def check_python_race_conditions(parsed: ParsedFile) -> list[FindingItem]:
    """Detect Python thread targets mutating global state without a threading Lock."""
    if parsed.language != "python" or parsed.raw_tree is None:
        return []

    findings: list[FindingItem] = []
    tree = parsed.raw_tree

    # Collect target function names passed to `threading.Thread(target=...)`
    thread_targets: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn_name = ""
            if isinstance(node.func, ast.Attribute):
                fn_name = node.func.attr
            elif isinstance(node.func, ast.Name):
                fn_name = node.func.id
            if fn_name == "Thread":
                for kw in node.keywords:
                    if kw.arg == "target" and isinstance(kw.value, ast.Name):
                        thread_targets.add(kw.value.id)

    # Check each thread target function for unsynchronized `global` mutations
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name not in thread_targets:
                continue
            has_global = any(isinstance(sub, ast.Global) for sub in ast.walk(node))
            src_slice = slice_lines(
                parsed.lines,
                node.lineno,
                getattr(node, "end_lineno", node.lineno) or node.lineno,
            )
            has_lock = "Lock" in src_slice or "lock" in src_slice.lower()
            if has_global and not has_lock:
                end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=node.lineno,
                        line_end=end_line,
                        severity="HIGH",
                        category="Race Condition",
                        rule_id="RACE002",
                        message=(
                            f"Thread target `{node.name}` modifies `global` state without "
                            f"`threading.Lock` synchronization."
                        ),
                        code_snippet=src_slice,
                    )
                )

    return findings
