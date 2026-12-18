from collections.abc import Iterator  # Typing for AST node generator
import tree_sitter_cpp as tscpp  # Precompiled Tree-sitter C++ grammar bindings
from tree_sitter import Language, Node, Parser  # Core Tree-sitter parser & node types

from app.parser.base import ParsedFile, ParsedSymbol, slice_lines  # Shared parser dataclasses

_CPP_LANGUAGE = Language(tscpp.language())  # Load C++ grammar once at module import


def _create_cpp_parser() -> Parser:
    """Instantiate a Tree-sitter Parser bound to the C++ grammar."""
    return Parser(_CPP_LANGUAGE)


def walk_nodes(node: Node) -> Iterator[Node]:
    """Depth-first traversal over a tree-sitter AST."""
    yield node  # Emit current AST node
    for child in node.children:  # Recursively yield all child nodes
        yield from walk_nodes(child)


def node_text(node: Node, source_bytes: bytes) -> str:
    """Decode the exact UTF-8 source slice covered by a Tree-sitter node."""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_function_name(func_node: Node, source_bytes: bytes) -> str:
    """Extract C++ function or method identifier from a function_definition declarator."""
    declarator = func_node.child_by_field_name("declarator")  # Fetch function declarator subtree
    if declarator is None:
        return "<anonymous>"

    # Prefer qualified names (e.g. AudioBuffer::process_frame) or plain identifiers
    for sub in walk_nodes(declarator):
        if sub.type in ("qualified_identifier", "field_identifier", "identifier"):
            return node_text(sub, source_bytes)
    return node_text(declarator, source_bytes).split("(")[0].strip()  # Fallback before parameter list


def _extract_type_name(type_node: Node, source_bytes: bytes) -> str:
    """Extract class or struct name from a class_specifier / struct_specifier node."""
    name_node = type_node.child_by_field_name("name")  # Look up type_identifier child
    if name_node is not None:
        return node_text(name_node, source_bytes)
    return "<anonymous>"


def parse_cpp_file(file_path: str, source: str) -> ParsedFile:
    """Parse C/C++ source/header into a tree-sitter AST and extract symbols."""
    lines = source.splitlines()  # Split source lines for snippet extraction
    source_bytes = source.encode("utf-8", errors="replace")  # Tree-sitter indexes by UTF-8 byte offsets
    parser = _create_cpp_parser()  # Create parser instance
    tree = parser.parse(source_bytes)  # Build concrete/abstract syntax tree

    symbols: list[ParsedSymbol] = []  # Extracted functions, classes, and structs
    errors: list[str] = []  # Syntax error locations reported by Tree-sitter

    for node in walk_nodes(tree.root_node):
        if node.type == "ERROR" or node.is_missing:
            errors.append(f"Parse issue near line {node.start_point[0] + 1}")  # Convert 0-indexed row to 1-indexed
        elif node.type == "function_definition":
            start_line = node.start_point[0] + 1  # Function start line
            end_line = node.end_point[0] + 1  # Function end line
            symbols.append(
                ParsedSymbol(
                    name=_extract_function_name(node, source_bytes),
                    kind="function",
                    file_path=file_path,
                    language="cpp",
                    start_line=start_line,
                    end_line=end_line,
                    code=slice_lines(lines, start_line, end_line),
                )
            )
        elif node.type in ("class_specifier", "struct_specifier"):
            # Only capture full definitions (with a body), skipping forward declarations like `class Foo;`
            if node.child_by_field_name("body") is not None:
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1
                symbols.append(
                    ParsedSymbol(
                        name=_extract_type_name(node, source_bytes),
                        kind="class" if node.type == "class_specifier" else "struct",
                        file_path=file_path,
                        language="cpp",
                        start_line=start_line,
                        end_line=end_line,
                        code=slice_lines(lines, start_line, end_line),
                    )
                )

    symbols.sort(key=lambda s: s.start_line)  # Keep symbols sorted by appearance in file
    return ParsedFile(
        file_path=file_path,
        language="cpp",
        source=source,
        lines=lines,
        symbols=symbols,
        parse_errors=errors,
        raw_tree=tree,
    )
