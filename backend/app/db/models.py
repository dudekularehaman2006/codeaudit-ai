import uuid  # Generates unique UUID4 identifiers for database primary keys
from datetime import datetime, timezone  # UTC timestamp helpers
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text  # Column data types
from sqlalchemy.orm import Mapped, mapped_column, relationship  # Typed SQLAlchemy 2.0 ORM mappings

from app.db.database import Base  # Shared declarative Base


def _uuid_str() -> str:
    """Return a stringified UUID4 compatible with both SQLite and PostgreSQL."""
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


class AuditScan(Base):
    """Represents one repository or file-bundle audit run."""

    __tablename__ = "audit_scans"  # Backing SQL table name

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)  # Unique scan ID
    user_id: Mapped[str] = mapped_column(String(128), default="demo-user", index=True)  # Owner user ID
    repo_name: Mapped[str] = mapped_column(String(255))  # Project/repository display name
    repo_source: Mapped[str] = mapped_column(Text)  # URL, local folder path, or upload URI
    source_type: Mapped[str] = mapped_column(String(32), default="sample")  # sample | github | local | upload | paste
    total_files: Mapped[int] = mapped_column(Integer, default=0)  # Number of source files parsed
    total_findings: Mapped[int] = mapped_column(Integer, default=0)  # Count of open (unresolved) findings
    memory_leaks: Mapped[int] = mapped_column(Integer, default=0)  # Open memory leak findings
    race_conditions: Mapped[int] = mapped_column(Integer, default=0)  # Open race condition findings
    anti_patterns: Mapped[int] = mapped_column(Integer, default=0)  # Open anti-pattern findings
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)  # Creation time

    # Cascade deletes ensure deleting a scan removes all child files, findings, and chats
    files: Mapped[list["RepoFile"]] = relationship(
        back_populates="scan", cascade="all, delete-orphan"
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="scan", cascade="all, delete-orphan"
    )
    chat_messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="scan", cascade="all, delete-orphan"
    )


class RepoFile(Base):
    """Stores full source text of an audited file for editing, re-auditing, and ZIP export."""

    __tablename__ = "repo_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)  # Unique file row ID
    scan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audit_scans.id", ondelete="CASCADE"), index=True
    )  # Parent scan foreign key
    file_path: Mapped[str] = mapped_column(Text)  # Relative file path inside project
    language: Mapped[str] = mapped_column(String(32))  # Language tag (python, cpp, java, etc.)
    content: Mapped[str] = mapped_column(Text)  # Current source text (updated when rectified/saved)

    scan: Mapped["AuditScan"] = relationship(back_populates="files")  # Back-reference to parent scan


class Finding(Base):
    """Represents a single detected bug, anti-pattern, or security issue plus AI patch state."""

    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)  # Unique finding ID
    scan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audit_scans.id", ondelete="CASCADE"), index=True
    )  # Parent scan foreign key
    file_path: Mapped[str] = mapped_column(Text)  # File path containing the issue
    line_start: Mapped[int] = mapped_column(Integer)  # First line of finding
    line_end: Mapped[int] = mapped_column(Integer)  # Last line of finding
    severity: Mapped[str] = mapped_column(String(32))  # CRITICAL | HIGH | MEDIUM | LOW
    category: Mapped[str] = mapped_column(String(64))  # Bug classification category
    rule_id: Mapped[str] = mapped_column(String(32))  # Deterministic rule code (e.g. MEM002)
    message: Mapped[str] = mapped_column(Text)  # Explanation of what triggered the rule
    code_snippet: Mapped[str] = mapped_column(Text)  # Original flagged source lines
    ai_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)  # Groq root-cause text
    suggested_patch: Mapped[str | None] = mapped_column(Text, nullable=True)  # Unified diff text
    patched_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)  # Replacement code block
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)  # AST syntax & rule-clear verification flag
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)  # True after fix applied/rectified

    scan: Mapped["AuditScan"] = relationship(back_populates="findings")  # Back-reference to parent scan


class ChatMessage(Base):
    """Persists natural-language Q&A messages and file/line citations for a scan."""

    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)  # Unique message ID
    scan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audit_scans.id", ondelete="CASCADE"), index=True
    )  # Parent scan foreign key
    role: Mapped[str] = mapped_column(String(32))  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)  # Message markdown/text content
    citations_json: Mapped[str] = mapped_column(Text, default="[]")  # Serialized list of CitationOut dicts
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)  # Creation time

    scan: Mapped["AuditScan"] = relationship(back_populates="chat_messages")  # Back-reference to parent scan
