from datetime import datetime  # Timestamp field typing
from typing import Literal  # Strict enum validation for source types
from pydantic import BaseModel, Field  # Request/response schema validation


class ScanCreateRequest(BaseModel):
    """Request body for sample, GitHub URL, or local directory audits."""

    source_type: Literal["sample", "github", "local"] = "sample"  # Ingestion method
    target: str = ""  # GitHub HTTPS URL or local folder path


class UploadedFileIn(BaseModel):
    """Single source file submitted via browser upload or paste editor."""

    file_path: str = Field(min_length=1, max_length=512)  # Relative file path / filename
    content: str  # Raw UTF-8 text content


class UploadScanRequest(BaseModel):
    """Request body for auditing uploaded files or pasted snippets."""

    repo_name: str = Field(default="uploaded-project", min_length=1, max_length=120)
    source_type: Literal["upload", "paste"] = "upload"
    files: list[UploadedFileIn] = Field(min_length=1)


class FindingOut(BaseModel):
    """Serialized static/AST finding returned to the UI."""

    id: str
    scan_id: str
    file_path: str
    line_start: int
    line_end: int
    severity: str
    category: str
    rule_id: str
    message: str
    code_snippet: str
    ai_explanation: str | None = None
    suggested_patch: str | None = None
    patched_snippet: str | None = None
    is_verified: bool = False
    is_resolved: bool = False


class CitationOut(BaseModel):
    """Source symbol location cited by Semantic RAG or AuditBot."""

    file_path: str
    symbol_name: str
    start_line: int
    end_line: int


class ChatMessageOut(BaseModel):
    """Serialized Q&A message including optional code citations."""

    id: str
    scan_id: str
    role: str
    content: str
    citations: list[CitationOut] = Field(default_factory=list)
    created_at: datetime


class RepoFileOut(BaseModel):
    """Stored file path, language, and current content for the Code Studio editor."""

    file_path: str
    language: str
    content: str


class ScanSummaryOut(BaseModel):
    """Aggregate metrics for a scan shown in history lists and KPI cards."""

    id: str
    repo_name: str
    repo_source: str
    source_type: str
    total_files: int
    total_findings: int
    resolved_findings: int = 0
    memory_leaks: int
    race_conditions: int
    anti_patterns: int
    created_at: datetime


class ScanDetailOut(ScanSummaryOut):
    """Full scan payload including all findings, chat messages, and stored source files."""

    findings: list[FindingOut] = Field(default_factory=list)
    chat_messages: list[ChatMessageOut] = Field(default_factory=list)
    files: list[RepoFileOut] = Field(default_factory=list)


class ChatRequest(BaseModel):
    """User question sent to Codebase Semantic Q&A."""

    question: str = Field(min_length=1, max_length=2000)


class FileSaveRequest(BaseModel):
    """Edited file payload saved & re-audited from the File Editor tab."""

    file_path: str = Field(min_length=1, max_length=512)
    content: str


class FileRectifyRequest(BaseModel):
    """Target file path for AI full-file minor & major rectification."""

    file_path: str = Field(min_length=1, max_length=512)


class FileRectifyResponse(BaseModel):
    """Result of full-file AI rectification including updated scan state and diff."""

    scan: ScanDetailOut
    summary: str
    unified_diff: str
    remaining_count: int
    is_clean: bool


class FileSaveResponse(BaseModel):
    """Result of saving manual edits and re-running AST/static verification."""

    scan: ScanDetailOut
    remaining_count: int
    is_clean: bool


class SaveDiskResponse(BaseModel):
    """Confirmation of writing rectified files back to a local folder."""

    saved_files: int
    target_dir: str


class AssistantHistoryItem(BaseModel):
    """Prior turn in AuditBot conversation history."""

    role: str
    content: str


class AssistantRequest(BaseModel):
    """Request payload for the floating AuditBot assistant."""

    message: str = Field(min_length=1, max_length=2000)
    scan_id: str | None = None
    history: list[AssistantHistoryItem] = Field(default_factory=list)


class AssistantResponse(BaseModel):
    """AuditBot reply plus optional repository citations."""

    reply: str
    citations: list[CitationOut] = Field(default_factory=list)
