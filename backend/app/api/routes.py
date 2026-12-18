import io  # In-memory byte stream for building ZIP exports without temp files
import json  # Serializes/deserializes chat citations
import shutil  # Cleans up temporary GitHub clone & FAISS cache folders
import subprocess  # Runs `git clone --depth 1` safely without shell=True
import tempfile  # Creates isolated temporary clone directories
import uuid  # Generates unique IDs for scans, files, findings, and messages
import zipfile  # Creates downloadable .zip archives of rectified projects
from pathlib import Path  # Cross-platform path validation and traversal guards

from fastapi import APIRouter, Depends, HTTPException, status  # FastAPI routing & dependency injection
from fastapi.responses import StreamingResponse  # Streams generated ZIP archive to browser
from sqlalchemy.orm import Session  # SQLAlchemy DB session

from app.api.schemas import (
    AssistantRequest,
    AssistantResponse,
    ChatMessageOut,
    ChatRequest,
    CitationOut,
    FileRectifyRequest,
    FileRectifyResponse,
    FileSaveRequest,
    FileSaveResponse,
    FindingOut,
    RepoFileOut,
    SaveDiskResponse,
    ScanCreateRequest,
    ScanDetailOut,
    ScanSummaryOut,
    UploadScanRequest,
)
from app.auditor.engine import (
    audit_in_memory_files,
    audit_parsed_file,
    audit_repository,
    parse_single_source,
)
from app.auth.supabase_auth import AuthUser, get_current_user  # Auth / Demo Mode guard
from app.config import settings  # Reads cache_dir and sample_repo_path
from app.db.database import get_db  # Per-request SQLAlchemy session generator
from app.db.models import AuditScan, ChatMessage, Finding, RepoFile  # ORM tables
from app.llm.groq_service import (
    answer_codebase_question,
    ask_assistant_bot,
    generate_patch_and_explanation,
    rectify_full_file,
)
from app.rag.chunker import chunk_parsed_files  # AST-boundary chunker
from app.rag.vector_store import build_scan_index, rebuild_index_from_sources, search_scan  # FAISS operations

router = APIRouter(prefix="/api", tags=["codeaudit"])  # Prefix all API routes with /api


def _finding_to_out(f: Finding) -> FindingOut:
    """Map ORM Finding row to Pydantic FindingOut response."""
    return FindingOut(
        id=f.id,
        scan_id=f.scan_id,
        file_path=f.file_path,
        line_start=f.line_start,
        line_end=f.line_end,
        severity=f.severity,
        category=f.category,
        rule_id=f.rule_id,
        message=f.message,
        code_snippet=f.code_snippet,
        ai_explanation=f.ai_explanation,
        suggested_patch=f.suggested_patch,
        patched_snippet=f.patched_snippet,
        is_verified=f.is_verified,
        is_resolved=f.is_resolved,
    )


def _chat_to_out(msg: ChatMessage) -> ChatMessageOut:
    """Map ORM ChatMessage row to Pydantic ChatMessageOut including parsed citations."""
    raw_cits = json.loads(msg.citations_json or "[]")
    return ChatMessageOut(
        id=msg.id,
        scan_id=msg.scan_id,
        role=msg.role,
        content=msg.content,
        citations=[CitationOut(**c) for c in raw_cits],
        created_at=msg.created_at,
    )


def _scan_to_summary(scan: AuditScan, resolved_count: int = 0) -> ScanSummaryOut:
    """Map ORM AuditScan row to summary metrics schema."""
    return ScanSummaryOut(
        id=scan.id,
        repo_name=scan.repo_name,
        repo_source=scan.repo_source,
        source_type=scan.source_type,
        total_files=scan.total_files,
        total_findings=scan.total_findings,
        resolved_findings=resolved_count,
        memory_leaks=scan.memory_leaks,
        race_conditions=scan.race_conditions,
        anti_patterns=scan.anti_patterns,
        created_at=scan.created_at,
    )


def _build_scan_detail(db: Session, scan: AuditScan) -> ScanDetailOut:
    """Assemble full ScanDetailOut with findings, chat history, and file snapshots."""
    findings = db.query(Finding).filter(Finding.scan_id == scan.id).all()
    chats = (
        db.query(ChatMessage)
        .filter(ChatMessage.scan_id == scan.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    files = (
        db.query(RepoFile)
        .filter(RepoFile.scan_id == scan.id)
        .order_by(RepoFile.file_path.asc())
        .all()
    )
    resolved_count = sum(1 for f in findings if f.is_resolved)
    return ScanDetailOut(
        **_scan_to_summary(scan, resolved_count=resolved_count).model_dump(),
        findings=[_finding_to_out(f) for f in findings],
        chat_messages=[_chat_to_out(m) for m in chats],
        files=[RepoFileOut(file_path=r.file_path, language=r.language, content=r.content) for r in files],
    )


def _recalculate_scan_counts(db: Session, scan: AuditScan) -> None:
    """Recompute open issue counters on AuditScan after fixes or manual edits."""
    all_findings = db.query(Finding).filter(Finding.scan_id == scan.id).all()
    open_findings = [f for f in all_findings if not f.is_resolved]
    scan.total_findings = len(open_findings)
    scan.memory_leaks = sum(1 for f in open_findings if f.category == "Memory Leak")
    scan.race_conditions = sum(1 for f in open_findings if f.category == "Race Condition")
    scan.anti_patterns = sum(1 for f in open_findings if f.category == "Anti-Pattern")


def _reaudit_and_sync_file(
    db: Session,
    scan: AuditScan,
    repo_file: RepoFile,
    new_content: str,
) -> int:
    """Update RepoFile content, re-run AST/static rules, mark cleared findings resolved, and add new ones."""
    repo_file.content = new_content  # Persist updated source code
    parsed = parse_single_source(repo_file.file_path, new_content)
    fresh_items = audit_parsed_file(parsed) if parsed is not None else []

    existing_open = (
        db.query(Finding)
        .filter(
            Finding.scan_id == scan.id,
            Finding.file_path == repo_file.file_path,
            Finding.is_resolved == False,  # noqa: E712
        )
        .all()
    )

    fresh_keys = {(item.rule_id, item.code_snippet.strip()) for item in fresh_items}
    existing_keys = set()

    # Mark previously open findings as resolved if they no longer trigger on re-audit
    for old in existing_open:
        key = (old.rule_id, old.code_snippet.strip())
        if key not in fresh_keys:
            old.is_resolved = True
            old.is_verified = True
        else:
            existing_keys.add(key)

    # Insert any newly introduced issues
    for item in fresh_items:
        key = (item.rule_id, item.code_snippet.strip())
        if key not in existing_keys:
            db.add(
                Finding(
                    id=str(uuid.uuid4()),
                    scan_id=scan.id,
                    file_path=item.file_path,
                    line_start=item.line_start,
                    line_end=item.line_end,
                    severity=item.severity,
                    category=item.category,
                    rule_id=item.rule_id,
                    message=item.message,
                    code_snippet=item.code_snippet,
                    is_resolved=False,
                )
            )
            existing_keys.add(key)

    db.flush()
    _recalculate_scan_counts(db, scan)

    # Refresh FAISS index so RAG searches reflect the updated code
    all_files = db.query(RepoFile).filter(RepoFile.scan_id == scan.id).all()
    rebuild_index_from_sources(scan.id, [(rf.file_path, rf.content) for rf in all_files])

    return len(fresh_items)


def _persist_parsed_scan(
    db: Session,
    user: AuthUser,
    repo_name: str,
    repo_source: str,
    source_type: str,
    parsed_files,
    findings,
) -> ScanDetailOut:
    """Save scan metadata, source snapshots, findings, and FAISS vectors in one transaction."""
    scan_id = str(uuid.uuid4())
    mem_count = sum(1 for f in findings if f.category == "Memory Leak")
    race_count = sum(1 for f in findings if f.category == "Race Condition")
    anti_count = sum(1 for f in findings if f.category == "Anti-Pattern")

    scan = AuditScan(
        id=scan_id,
        user_id=user.user_id,
        repo_name=repo_name,
        repo_source=repo_source,
        source_type=source_type,
        total_files=len(parsed_files),
        total_findings=len(findings),
        memory_leaks=mem_count,
        race_conditions=race_count,
        anti_patterns=anti_count,
    )
    db.add(scan)

    for pf in parsed_files:
        db.add(
            RepoFile(
                id=str(uuid.uuid4()),
                scan_id=scan_id,
                file_path=pf.file_path,
                language=pf.language,
                content=pf.source,
            )
        )

    for item in findings:
        db.add(
            Finding(
                id=str(uuid.uuid4()),
                scan_id=scan_id,
                file_path=item.file_path,
                line_start=item.line_start,
                line_end=item.line_end,
                severity=item.severity,
                category=item.category,
                rule_id=item.rule_id,
                message=item.message,
                code_snippet=item.code_snippet,
            )
        )

    chunks = chunk_parsed_files(parsed_files)
    build_scan_index(scan_id, chunks)

    db.commit()
    db.refresh(scan)
    return _build_scan_detail(db, scan)


def _clone_github_repo(url: str) -> tuple[Path, str]:
    """Shallow-clone a public HTTPS GitHub repository into an isolated temp directory."""
    clean_url = url.strip()
    if not clean_url.startswith("https://"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub URL must start with https://",
        )
    tmp_dir = Path(tempfile.mkdtemp(prefix="codeaudit_"))
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", clean_url, str(tmp_dir / "repo")],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except FileNotFoundError as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="git binary is not installed on the server.",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=status.HTTP_408_REQUEST_TIMEOUT,
            detail="Timed out cloning GitHub repository.",
        ) from exc

    if proc.returncode != 0:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to clone repository: {proc.stderr.strip() or 'unknown git error'}",
        )

    repo_name = clean_url.rstrip("/").split("/")[-1].removesuffix(".git") or "github-repo"
    return tmp_dir, repo_name


def _get_user_scan(db: Session, scan_id: str, user: AuthUser) -> AuditScan:
    """Fetch scan by ID and enforce ownership (allowing Demo Mode access)."""
    scan = db.query(AuditScan).filter(AuditScan.id == scan_id).first()
    if scan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")
    if scan.user_id != user.user_id and not user.is_demo:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    return scan


@router.post("/scans", response_model=ScanDetailOut, status_code=status.HTTP_201_CREATED)
def create_scan(
    payload: ScanCreateRequest,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> ScanDetailOut:
    """Ingest and audit the built-in sample repo, a GitHub URL, or a local directory."""
    temp_root: Path | None = None
    try:
        if payload.source_type == "sample":
            repo_path = settings.sample_repo_path
            if not repo_path.exists():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Sample repository not found on server.",
                )
            repo_name = "root_mind_exemplar"
            repo_source = "sample://root_mind_exemplar"
        elif payload.source_type == "github":
            if not payload.target.strip():
                raise HTTPException(status_code=400, detail="GitHub URL is required.")
            temp_root, repo_name = _clone_github_repo(payload.target)
            repo_path = temp_root / "repo"
            repo_source = payload.target.strip()
        else:
            local_path = Path(payload.target.strip()).expanduser()
            if not local_path.exists() or not local_path.is_dir():
                raise HTTPException(status_code=400, detail="Local directory does not exist.")
            repo_path = local_path
            repo_name = local_path.name or "local-repo"
            repo_source = str(local_path)

        parsed_files, findings = audit_repository(repo_path)
        return _persist_parsed_scan(
            db=db,
            user=user,
            repo_name=repo_name,
            repo_source=repo_source,
            source_type=payload.source_type,
            parsed_files=parsed_files,
            findings=findings,
        )
    finally:
        if temp_root is not None:  # Always remove temporary GitHub clone directory
            shutil.rmtree(temp_root, ignore_errors=True)


@router.post("/scans/upload", response_model=ScanDetailOut, status_code=status.HTTP_201_CREATED)
def create_upload_scan(
    payload: UploadScanRequest,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> ScanDetailOut:
    """Ingest and audit user-uploaded files or pasted code snippets of any language."""
    sanitized: list[tuple[str, str]] = []
    for item in payload.files:
        clean_path = item.file_path.replace("\\", "/").lstrip("/")
        if not clean_path or ".." in Path(clean_path).parts:  # Block path traversal
            continue
        sanitized.append((clean_path, item.content))

    if not sanitized:
        raise HTTPException(status_code=400, detail="No valid source files provided.")

    parsed_files, findings = audit_in_memory_files(sanitized)
    if not parsed_files:
        raise HTTPException(status_code=400, detail="Uploaded files could not be parsed as text/code.")

    return _persist_parsed_scan(
        db=db,
        user=user,
        repo_name=payload.repo_name.strip() or "uploaded-project",
        repo_source=f"{payload.source_type}://{payload.repo_name.strip()}",
        source_type=payload.source_type,
        parsed_files=parsed_files,
        findings=findings,
    )


@router.get("/scans", response_model=list[ScanSummaryOut])
def list_scans(
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> list[ScanSummaryOut]:
    """List recent audit scans visible to the active user."""
    query = db.query(AuditScan)
    if not user.is_demo:
        query = query.filter(AuditScan.user_id.in_([user.user_id, "demo-user"]))
    scans = query.order_by(AuditScan.created_at.desc()).limit(30).all()
    results: list[ScanSummaryOut] = []
    for s in scans:
        resolved_cnt = (
            db.query(Finding)
            .filter(Finding.scan_id == s.id, Finding.is_resolved == True)  # noqa: E712
            .count()
        )
        results.append(_scan_to_summary(s, resolved_count=resolved_cnt))
    return results


@router.get("/scans/{scan_id}", response_model=ScanDetailOut)
def get_scan(
    scan_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> ScanDetailOut:
    """Return full scan details including findings, files, and chat messages."""
    scan = _get_user_scan(db, scan_id, user)
    return _build_scan_detail(db, scan)


@router.get("/scans/{scan_id}/files", response_model=list[RepoFileOut])
def get_scan_files(
    scan_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> list[RepoFileOut]:
    """Return stored file snapshots for a scan."""
    _get_user_scan(db, scan_id, user)
    rows = db.query(RepoFile).filter(RepoFile.scan_id == scan_id).order_by(RepoFile.file_path).all()
    return [RepoFileOut(file_path=r.file_path, language=r.language, content=r.content) for r in rows]


@router.put("/scans/{scan_id}/files", response_model=FileSaveResponse)
def save_scan_file(
    scan_id: str,
    payload: FileSaveRequest,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> FileSaveResponse:
    """Save manual edits to a file and immediately re-audit it for remaining errors."""
    scan = _get_user_scan(db, scan_id, user)
    repo_file = (
        db.query(RepoFile)
        .filter(RepoFile.scan_id == scan_id, RepoFile.file_path == payload.file_path)
        .first()
    )
    if repo_file is None:
        raise HTTPException(status_code=404, detail="File not found in this scan.")

    remaining = _reaudit_and_sync_file(db, scan, repo_file, payload.content)
    db.commit()
    db.refresh(scan)

    return FileSaveResponse(
        scan=_build_scan_detail(db, scan),
        remaining_count=remaining,
        is_clean=remaining == 0,
    )


@router.post("/scans/{scan_id}/files/rectify", response_model=FileRectifyResponse)
def rectify_scan_file(
    scan_id: str,
    payload: FileRectifyRequest,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> FileRectifyResponse:
    """Use Groq AI to rectify all minor & major issues in a file, save, and re-audit."""
    scan = _get_user_scan(db, scan_id, user)
    repo_file = (
        db.query(RepoFile)
        .filter(RepoFile.scan_id == scan_id, RepoFile.file_path == payload.file_path)
        .first()
    )
    if repo_file is None:
        raise HTTPException(status_code=404, detail="File not found in this scan.")

    open_findings = (
        db.query(Finding)
        .filter(
            Finding.scan_id == scan_id,
            Finding.file_path == payload.file_path,
            Finding.is_resolved == False,  # noqa: E712
        )
        .all()
    )
    findings_dicts = [
        {
            "line_start": f.line_start,
            "severity": f.severity,
            "rule_id": f.rule_id,
            "category": f.category,
            "message": f.message,
        }
        for f in open_findings
    ]

    all_files = db.query(RepoFile).filter(RepoFile.scan_id == scan_id).all()
    retrieved = search_scan(
        scan_id,
        query=f"{payload.file_path} {' '.join(f['message'] for f in findings_dicts[:4])}",
        top_k=3,
        fallback_sources=[(rf.file_path, rf.content) for rf in all_files],
    )
    related_chunks = [c for c, _ in retrieved if c.file_path != payload.file_path]

    rect_res = rectify_full_file(
        file_path=repo_file.file_path,
        language=repo_file.language,
        file_source=repo_file.content,
        findings_list=findings_dicts,
        related_chunks=related_chunks,
    )

    remaining = _reaudit_and_sync_file(db, scan, repo_file, rect_res.rectified_content)
    db.commit()
    db.refresh(scan)

    return FileRectifyResponse(
        scan=_build_scan_detail(db, scan),
        summary=rect_res.summary,
        unified_diff=rect_res.unified_diff,
        remaining_count=remaining,
        is_clean=remaining == 0,
    )


@router.post("/scans/{scan_id}/save-disk", response_model=SaveDiskResponse)
def save_scan_to_disk(
    scan_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> SaveDiskResponse:
    """Write all updated RepoFile snapshots back to disk for local directory scans."""
    scan = _get_user_scan(db, scan_id, user)
    if scan.source_type != "local":
        raise HTTPException(
            status_code=400,
            detail="Saving directly to disk is only available for Local Directory scans. Use Download Clean ZIP for GitHub/Uploaded projects.",
        )

    root = Path(scan.repo_source).resolve()
    if not root.exists() or not root.is_dir():
        raise HTTPException(status_code=404, detail="Local target directory no longer exists.")

    rows = db.query(RepoFile).filter(RepoFile.scan_id == scan_id).all()
    saved_count = 0
    for row in rows:
        target_file = (root / row.file_path).resolve()
        if root not in target_file.parents and target_file != root:  # Prevent directory escape
            continue
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(row.content, encoding="utf-8")
        saved_count += 1

    return SaveDiskResponse(saved_files=saved_count, target_dir=str(root))


@router.get("/scans/{scan_id}/download")
def download_scan_zip(
    scan_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
):
    """Package all current (rectified) source files into a downloadable ZIP archive."""
    scan = _get_user_scan(db, scan_id, user)
    rows = db.query(RepoFile).filter(RepoFile.scan_id == scan_id).order_by(RepoFile.file_path).all()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for row in rows:
            zf.writestr(row.file_path, row.content)
    buf.seek(0)

    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in scan.repo_name)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}-rectified.zip"'},
    )


@router.delete("/scans/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scan(
    scan_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> None:
    """Delete a scan, its cascaded DB records, and its local FAISS cache directory."""
    scan = _get_user_scan(db, scan_id, user)
    cache_dir = Path(settings.cache_dir) / scan_id
    if cache_dir.exists():
        shutil.rmtree(cache_dir, ignore_errors=True)
    db.delete(scan)
    db.commit()


@router.post("/findings/{finding_id}/fix", response_model=FindingOut)
def generate_finding_fix(
    finding_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> FindingOut:
    """Retrieve FAISS context and generate a Groq AI explanation + AST-verified patch."""
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found.")

    _get_user_scan(db, finding.scan_id, user)

    repo_files = db.query(RepoFile).filter(RepoFile.scan_id == finding.scan_id).all()
    fallback_sources = [(rf.file_path, rf.content) for rf in repo_files]
    full_file_source = next(
        (rf.content for rf in repo_files if rf.file_path == finding.file_path),
        None,
    )

    search_query = f"{finding.category} {finding.file_path} {finding.message} {finding.code_snippet[:200]}"
    retrieved = search_scan(
        finding.scan_id,
        query=search_query,
        top_k=4,
        fallback_sources=fallback_sources,
    )
    related_chunks = [chunk for chunk, _ in retrieved]

    result = generate_patch_and_explanation(
        file_path=finding.file_path,
        line_start=finding.line_start,
        line_end=finding.line_end,
        severity=finding.severity,
        category=finding.category,
        rule_id=finding.rule_id,
        message=finding.message,
        code_snippet=finding.code_snippet,
        related_chunks=related_chunks,
        full_file_source=full_file_source,
    )

    finding.ai_explanation = result.explanation
    finding.suggested_patch = result.unified_diff
    finding.patched_snippet = result.patched_snippet
    finding.is_verified = result.is_verified

    db.commit()
    db.refresh(finding)
    return _finding_to_out(finding)


@router.post("/findings/{finding_id}/apply", response_model=ScanDetailOut)
def apply_finding_fix(
    finding_id: str,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> ScanDetailOut:
    """Apply a generated patch snippet to the stored file and re-audit the file."""
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found.")

    scan = _get_user_scan(db, finding.scan_id, user)
    if not finding.patched_snippet or not finding.patched_snippet.strip():
        raise HTTPException(
            status_code=400,
            detail="Generate a patch first before applying it.",
        )

    repo_file = (
        db.query(RepoFile)
        .filter(RepoFile.scan_id == scan.id, RepoFile.file_path == finding.file_path)
        .first()
    )
    if repo_file is None:
        raise HTTPException(status_code=404, detail="Source file not found.")

    if finding.code_snippet and finding.code_snippet in repo_file.content:
        new_content = repo_file.content.replace(finding.code_snippet, finding.patched_snippet, 1)
    else:
        raise HTTPException(
            status_code=409,
            detail="Source snippet changed since scan; use 'Rectify All Issues in File' or edit in the code editor.",
        )

    finding.is_resolved = True
    _reaudit_and_sync_file(db, scan, repo_file, new_content)
    db.commit()
    db.refresh(scan)
    return _build_scan_detail(db, scan)


@router.post("/scans/{scan_id}/chat", response_model=ChatMessageOut)
def chat_with_codebase(
    scan_id: str,
    payload: ChatRequest,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> ChatMessageOut:
    """Answer a natural-language question about the scanned repository via FAISS + Groq."""
    _get_user_scan(db, scan_id, user)

    repo_files = db.query(RepoFile).filter(RepoFile.scan_id == scan_id).all()
    fallback_sources = [(rf.file_path, rf.content) for rf in repo_files]

    retrieved = search_scan(
        scan_id,
        query=payload.question,
        top_k=5,
        fallback_sources=fallback_sources,
    )
    chunks = [chunk for chunk, _ in retrieved]

    findings = (
        db.query(Finding)
        .filter(Finding.scan_id == scan_id, Finding.is_resolved == False)  # noqa: E712
        .all()
    )
    findings_summary = "\n".join(
        f"- [{f.severity}] {f.category} ({f.rule_id}) at {f.file_path}:{f.line_start}: {f.message}"
        for f in findings[:25]
    ) or "0 open findings remaining (all clear)."

    user_msg = ChatMessage(
        id=str(uuid.uuid4()),
        scan_id=scan_id,
        role="user",
        content=payload.question.strip(),
        citations_json="[]",
    )
    db.add(user_msg)

    answer_res = answer_codebase_question(
        question=payload.question.strip(),
        retrieved_chunks=chunks,
        findings_summary=findings_summary,
    )

    ai_msg = ChatMessage(
        id=str(uuid.uuid4()),
        scan_id=scan_id,
        role="assistant",
        content=answer_res.answer,
        citations_json=json.dumps(answer_res.citations),
    )
    db.add(ai_msg)
    db.commit()
    db.refresh(ai_msg)

    return _chat_to_out(ai_msg)


@router.post("/assistant", response_model=AssistantResponse)
def assistant_bot(
    payload: AssistantRequest,
    db: Session = Depends(get_db),
    user: AuthUser = Depends(get_current_user),
) -> AssistantResponse:
    """Handle AuditBot requests for platform help or repo-aware debugging."""
    scan_context = ""
    chunks = []

    if payload.scan_id:  # Enrich AuditBot with active scan summary & FAISS chunks when open
        scan = _get_user_scan(db, payload.scan_id, user)
        repo_files = db.query(RepoFile).filter(RepoFile.scan_id == scan.id).all()
        findings = db.query(Finding).filter(Finding.scan_id == scan.id).all()
        open_count = sum(1 for f in findings if not f.is_resolved)
        resolved_count = sum(1 for f in findings if f.is_resolved)
        scan_context = (
            f"Repo: {scan.repo_name} ({scan.total_files} files, "
            f"{open_count} open findings, {resolved_count} resolved)\n"
            + "\n".join(
                f"- [{f.severity}] {f.file_path}:{f.line_start} ({f.rule_id}): {f.message}"
                for f in findings
                if not f.is_resolved
            )[:1500]
        )
        retrieved = search_scan(
            scan.id,
            query=payload.message,
            top_k=4,
            fallback_sources=[(rf.file_path, rf.content) for rf in repo_files],
        )
        chunks = [c for c, _ in retrieved]

    res = ask_assistant_bot(
        message=payload.message.strip(),
        history=[h.model_dump() for h in payload.history],
        scan_context=scan_context,
        retrieved_chunks=chunks,
    )
    return AssistantResponse(
        reply=res.answer,
        citations=[CitationOut(**c) for c in res.citations],
    )
