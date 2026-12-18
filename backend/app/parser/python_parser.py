import ast  # Python standard-library Abstract Syntax Tree parser
from app.parser.base import ParsedFile, ParsedSymbol, slice_lines  # Shared parser data models


def parse_python_file(file_path: str, source: str) -> ParsedFile:
    """Parse Python source into an AST and extract functions/classes."""
    lines = source.splitlines()  # Split source once for fast line slicing
    symbols: list[ParsedSymbol] = []  # Extracted function and class blocks
    errors: list[str] = []  # Any Python syntax errors discovered
    tree: ast.Module | None = None  # Will hold root AST module node

    try:
        tree = ast.parse(source, filename=file_path)  # Compile source into Python AST
    except SyntaxError as exc:
        # Record syntax error line and message instead of crashing the auditor
        errors.append(f"SyntaxError at line {exc.lineno}: {exc.msg}")
        return ParsedFile(
            file_path=file_path,
            language="python",
            source=source,
            lines=lines,
            symbols=symbols,
            parse_errors=errors,
            raw_tree=None,
        )

    # Walk every AST node to collect functions and classes
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", node.lineno) or node.lineno  # Resolve end line
            symbols.append(
                ParsedSymbol(
                    name=node.name,
                    kind="function",
                    file_path=file_path,
                    language="python",
                    start_line=node.lineno,
                    end_line=end_line,
                    code=slice_lines(lines, node.lineno, end_line),
                    metadata={"is_async": isinstance(node, ast.AsyncFunctionDef)},
                )
            )
        elif isinstance(node, ast.ClassDef):
            end_line = getattr(node, "end_lineno", node.lineno) or node.lineno  # Resolve class span
            symbols.append(
                ParsedSymbol(
                    name=node.name,
                    kind="class",
                    file_path=file_path,
                    language="python",
                    start_line=node.lineno,
                    end_line=end_line,
                    code=slice_lines(lines, node.lineno, end_line),
                )
            )

    symbols.sort(key=lambda s: s.start_line)  # Order symbols top-to-bottom as written in file
    return ParsedFile(
        file_path=file_path,
        language="python",
        source=source,
        lines=lines,
        symbols=symbols,
        parse_errors=errors,
        raw_tree=tree,
    )
