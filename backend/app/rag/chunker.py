from dataclasses import asdict, dataclass  # Dataclass & dict serialization for JSON index caching
from app.parser.base import ParsedFile  # Parsed file container produced by AST/generic parsers


@dataclass
class CodeChunk:
    """Single semantic unit (function, class, or module) indexed into FAISS."""

    chunk_id: str  # Unique chunk identifier (`file_path::symbol::idx`)
    file_path: str  # Relative path of source file
    symbol_name: str  # Function/class name or `<module>`
    kind: str  # "function", "class", "struct", "symbol", or "module"
    language: str  # Source language tag
    start_line: int  # 1-indexed start line
    end_line: int  # 1-indexed end line
    content: str  # Header metadata + exact source snippet for embedding

    def to_dict(self) -> dict:
        """Convert CodeChunk into a JSON-serializable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CodeChunk":
        """Reconstruct a CodeChunk from cached JSON metadata."""
        return cls(**data)


def chunk_parsed_files(parsed_files: list[ParsedFile]) -> list[CodeChunk]:
    """Create semantic code chunks aligned to AST function/class boundaries."""
    chunks: list[CodeChunk] = []

    for pf in parsed_files:
        if pf.symbols:  # Prefer clean AST function/class boundaries over arbitrary line splits
            for idx, sym in enumerate(pf.symbols):
                header = f"// File: {pf.file_path} | Symbol: {sym.kind} {sym.name} (L{sym.start_line}-L{sym.end_line})"
                chunks.append(
                    CodeChunk(
                        chunk_id=f"{pf.file_path}::{sym.name}::{idx}",
                        file_path=pf.file_path,
                        symbol_name=sym.name,
                        kind=sym.kind,
                        language=pf.language,
                        start_line=sym.start_line,
                        end_line=sym.end_line,
                        content=f"{header}\n{sym.code}",
                    )
                )
        elif pf.source.strip():  # Fallback for top-level scripts, configs, JSON, or SQL files
            total_lines = max(1, len(pf.lines))
            header = f"// File: {pf.file_path} | Module (L1-L{total_lines})"
            chunks.append(
                CodeChunk(
                    chunk_id=f"{pf.file_path}::module::0",
                    file_path=pf.file_path,
                    symbol_name="<module>",
                    kind="module",
                    language=pf.language,
                    start_line=1,
                    end_line=total_lines,
                    content=f"{header}\n{pf.source}",
                )
            )

    return chunks
