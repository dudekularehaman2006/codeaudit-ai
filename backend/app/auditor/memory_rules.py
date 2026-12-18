from app.auditor.base import FindingItem  # Normalized finding output type
from app.parser.base import ParsedFile, slice_lines  # ParsedFile container & line slicer
from app.parser.cpp_parser import node_text, walk_nodes  # Tree-sitter AST helpers

# Smart pointer constructs that safely manage heap lifetime via RAII
_SMART_POINTER_HINTS = ("unique_ptr", "shared_ptr", "make_unique", "make_shared")
# Standard C heap allocation calls tracked alongside C++ `new`
_C_ALLOC_FUNCS = {"malloc", "calloc", "realloc"}


def _has_smart_pointer_context(text: str) -> bool:
    """Return True if the declaration already wraps memory in an RAII smart pointer."""
    return any(hint in text for hint in _SMART_POINTER_HINTS)


def _extract_allocated_var(node, source_bytes: bytes) -> str | None:
    """Extract variable name from init_declarator or assignment_expression."""
    if node.type == "init_declarator":  # e.g. `float* scratch = new float[1024];`
        decl = node.child_by_field_name("declarator")
        if decl is not None:
            for sub in walk_nodes(decl):
                if sub.type == "identifier":
                    return node_text(sub, source_bytes)
    elif node.type == "assignment_expression":  # e.g. `scratch = new float[1024];`
        left = node.child_by_field_name("left")
        if left is not None:
            return node_text(left, source_bytes).strip()
    return None


def _is_raw_allocation_node(node, source_bytes: bytes) -> bool:
    """Return True if an AST node performs raw heap allocation (`new` or `malloc`/`calloc`/`realloc`)."""
    if node.type == "new_expression":
        return True
    if node.type == "call_expression":
        fn = node.child_by_field_name("function")
        if fn is not None and node_text(fn, source_bytes).strip() in _C_ALLOC_FUNCS:
            return True
    return False


def check_cpp_memory_leaks(parsed: ParsedFile) -> list[FindingItem]:
    """Detect raw heap allocations without matching cleanup or leaked on early returns."""
    if parsed.language != "cpp" or parsed.raw_tree is None:  # Run only on parsed C/C++ ASTs
        return []

    findings: list[FindingItem] = []  # Accumulated memory leak findings
    source_bytes = parsed.source.encode("utf-8", errors="replace")  # Byte buffer for Tree-sitter slicing
    root = parsed.raw_tree.root_node  # Root translation_unit node

    for func_node in walk_nodes(root):
        if func_node.type != "function_definition":  # Inspect one function scope at a time
            continue

        body = func_node.child_by_field_name("body")  # Compound statement body
        if body is None:
            continue

        func_start = func_node.start_point[0] + 1  # 1-indexed function start
        func_end = func_node.end_point[0] + 1  # 1-indexed function end

        # 1. Collect all raw heap allocations inside this function
        allocations: list[tuple[str, int]] = []
        for node in walk_nodes(body):
            if node.type in ("init_declarator", "assignment_expression"):
                full_text = node_text(node, source_bytes)
                if _has_smart_pointer_context(full_text):  # Skip safe smart-pointer allocations
                    continue
                val = node.child_by_field_name("value") or node.child_by_field_name("right")
                if val is not None and any(_is_raw_allocation_node(s, source_bytes) for s in walk_nodes(val)):
                    var_name = _extract_allocated_var(node, source_bytes)
                    if var_name:
                        allocations.append((var_name, node.start_point[0] + 1))

        # 2. Collect all `delete`/`free` cleanups and `return` statements in the function
        deletes: list[tuple[str, int]] = []
        returns: list[tuple[str, int]] = []

        for node in walk_nodes(body):
            if node.type == "delete_expression":
                deletes.append((node_text(node, source_bytes), node.start_point[0] + 1))
            elif node.type == "call_expression":
                fn = node.child_by_field_name("function")
                if fn is not None and node_text(fn, source_bytes).strip() == "free":
                    args = node.child_by_field_name("arguments")
                    arg_txt = node_text(args, source_bytes) if args else ""
                    deletes.append((arg_txt, node.start_point[0] + 1))
            elif node.type == "return_statement":
                returns.append((node_text(node, source_bytes), node.start_point[0] + 1))

        # 3. Verify every allocation has safe cleanup across all return paths
        for var_name, alloc_line in allocations:
            # Skip if function returns the pointer to caller (ownership transfer)
            if any(var_name in ret_txt for ret_txt, _ in returns):
                continue

            matching_cleanup_lines = [
                del_line for del_txt, del_line in deletes if var_name in del_txt
            ]

            # MEM001: No delete/free anywhere in function
            if not matching_cleanup_lines:
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=alloc_line,
                        line_end=min(func_end, alloc_line + 4),
                        severity="CRITICAL",
                        category="Memory Leak",
                        rule_id="MEM001",
                        message=(
                            f"Raw heap allocation assigned to `{var_name}` on line {alloc_line} "
                            f"has no matching `delete`/`free` or smart pointer wrapper."
                        ),
                        code_snippet=slice_lines(parsed.lines, func_start, func_end),
                    )
                )
                continue

            # MEM002: Cleanup exists, but an earlier `return` exits before cleanup executes
            latest_cleanup = max(matching_cleanup_lines)
            early_returns = [
                ret_line
                for ret_txt, ret_line in returns
                if alloc_line < ret_line < latest_cleanup and var_name not in ret_txt
            ]
            if early_returns:
                first_ret = early_returns[0]
                findings.append(
                    FindingItem(
                        file_path=parsed.file_path,
                        line_start=alloc_line,
                        line_end=first_ret,
                        severity="CRITICAL",
                        category="Memory Leak",
                        rule_id="MEM002",
                        message=(
                            f"Memory allocated for `{var_name}` on line {alloc_line} is leaked "
                            f"on early `return` at line {first_ret} before cleanup on line {latest_cleanup}."
                        ),
                        code_snippet=slice_lines(parsed.lines, func_start, func_end),
                    )
                )

    return findings
