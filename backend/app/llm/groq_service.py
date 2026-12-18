import difflib  # Computes unified diffs between original and patched source code
import json  # Parses structured JSON responses from Groq LLM
import re  # Strips markdown ```json fences when models wrap JSON output
from dataclasses import dataclass  # Result containers for patch, chat, and file rectification

import httpx  # Queries Groq's /openai/v1/models endpoint for active model discovery
from fastapi import HTTPException  # Surfaces clear upstream errors through FastAPI CORS middleware
from langchain_core.prompts import ChatPromptTemplate  # LangChain prompt builder
from langchain_groq import ChatGroq  # LangChain Groq inference wrapper

from app.auditor.engine import audit_parsed_file, parse_single_source  # Used to AST re-verify fixes
from app.config import settings  # Supplies GROQ_API_KEY and GROQ_MODEL
from app.rag.chunker import CodeChunk  # Retrieved FAISS context chunks

_RESOLVED_GROQ_MODEL: str | None = None  # Caches working model discovered via fallback
# Preference ranking when auto-selecting an active Groq chat/coding model
_PREFERRED_MODEL_HINTS = (
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "qwen",
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "llama",
)
# Exclude speech, audio transcription, moderation, and embedding models
_EXCLUDED_MODEL_HINTS = ("whisper", "tts", "safeguard", "guard", "playai", "orpheus", "embed")


def _discover_active_groq_model(api_key: str, failed_model: str) -> str | None:
    """Query Groq's /openai/v1/models endpoint and return the best active chat model."""
    try:
        resp = httpx.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10.0,
        )
        if resp.status_code != 200:
            return None
        items = resp.json().get("data", [])
    except Exception:
        return None

    candidates = [
        str(m.get("id", ""))
        for m in items
        if m.get("id")
        and m.get("id") != failed_model
        and not any(bad in str(m.get("id", "")).lower() for bad in _EXCLUDED_MODEL_HINTS)
    ]
    if not candidates:
        return None

    for hint in _PREFERRED_MODEL_HINTS:
        for cid in candidates:
            if hint in cid.lower():
                return cid
    return candidates[0]


def _invoke_groq_with_fallback(
    prompt: ChatPromptTemplate,
    payload: dict,
    temperature: float,
):
    """Invoke ChatGroq, auto-discovering an active Groq model if configured model is 404/retired."""
    global _RESOLVED_GROQ_MODEL

    model_name = _RESOLVED_GROQ_MODEL or settings.groq_model
    try:
        llm = ChatGroq(api_key=settings.groq_api_key, model=model_name, temperature=temperature)
        return (prompt | llm).invoke(payload)
    except Exception as exc:
        err_msg = str(exc)
        is_model_err = "model_not_found" in err_msg or "decommissioned" in err_msg or "404" in err_msg
        if is_model_err:
            fallback_model = _discover_active_groq_model(settings.groq_api_key, model_name)
            if fallback_model:
                try:
                    llm_fb = ChatGroq(
                        api_key=settings.groq_api_key,
                        model=fallback_model,
                        temperature=temperature,
                    )
                    res = (prompt | llm_fb).invoke(payload)
                    _RESOLVED_GROQ_MODEL = fallback_model  # Remember working model for future requests
                    return res
                except Exception as fb_exc:
                    raise HTTPException(
                        status_code=502,
                        detail=f"Groq API error (fallback model `{fallback_model}`): {fb_exc}",
                    ) from fb_exc
        raise HTTPException(status_code=502, detail=f"Groq API error: {exc}") from exc


@dataclass
class PatchResult:
    """Output of single-finding AI patch generation and AST verification."""

    explanation: str
    unified_diff: str
    patched_snippet: str
    is_verified: bool


@dataclass
class ChatAnswerResult:
    """Output of Codebase Q&A or AuditBot assistant call."""

    answer: str
    citations: list[dict]


def _strip_json_fences(raw: str) -> str:
    """Extract JSON payload when an LLM wraps its response inside ```json ... ``` fences."""
    cleaned = raw.strip()
    match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL)
    if match:
        return match.group(1).strip()
    return cleaned


def _verify_patched_code(
    file_path: str,
    rule_id: str,
    original_snippet: str,
    patched_snippet: str,
    full_file_source: str | None,
) -> bool:
    """Re-parse the patched code via AST and verify syntax + rule resolution."""
    if not patched_snippet.strip():
        return False

    candidate_source = patched_snippet
    if full_file_source and original_snippet and original_snippet in full_file_source:
        candidate_source = full_file_source.replace(original_snippet, patched_snippet, 1)

    parsed = parse_single_source(file_path, candidate_source)
    if parsed is None or parsed.parse_errors:  # Reject patches with syntax errors
        return False

    remaining_findings = audit_parsed_file(parsed)
    if candidate_source == patched_snippet:
        return not any(f.rule_id == rule_id for f in remaining_findings)

    return not any(
        f.rule_id == rule_id and f.code_snippet.strip() in patched_snippet
        for f in remaining_findings
    )


def _build_unified_diff(file_path: str, before: str, after: str) -> str:
    """Generate a standard unified diff between before and after source strings."""
    diff_lines = list(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}",
            lineterm="",
        )
    )
    return "\n".join(diff_lines) if diff_lines else ""


def generate_patch_and_explanation(
    file_path: str,
    line_start: int,
    line_end: int,
    severity: str,
    category: str,
    rule_id: str,
    message: str,
    code_snippet: str,
    related_chunks: list[CodeChunk],
    full_file_source: str | None = None,
) -> PatchResult:
    """Generate a context-aware explanation + patch via LangChain & Groq, then AST-verify."""
    if not settings.groq_api_key or settings.groq_api_key.startswith("gsk_your_"):
        return PatchResult(
            explanation=(
                f"Static AST rule `{rule_id}` ({category}) flagged `{file_path}:{line_start}-{line_end}`: "
                f"{message}\n\n"
                "Configure `GROQ_API_KEY` in `backend/.env` to enable live LangChain + Groq AI patch generation."
            ),
            unified_diff="",
            patched_snippet="",
            is_verified=False,
        )

    context_block = "\n\n".join(c.content for c in related_chunks) or "No additional cross-file context."

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are CodeAudit AI, a senior C++ and Python security & debugging engineer. "
                "Analyze the AST finding and retrieved repository context, then respond ONLY with valid JSON "
                "containing exactly these keys:\n"
                '- "explanation": concise, clear root-cause explanation in plain English.\n'
                '- "patched_snippet": the complete fixed replacement for the flagged code snippet (valid C++ or Python, preserving surrounding signatures/style).\n'
                '- "unified_diff": standard unified diff showing the exact changes.\n'
                "Do not include markdown outside the JSON object.",
            ),
            (
                "human",
                "Finding:\n"
                "- File: {file_path} (Lines {line_start}-{line_end})\n"
                "- Severity: {severity} | Category: {category} | Rule: {rule_id}\n"
                "- Issue: {message}\n\n"
                "Flagged Code Snippet:\n```\n{code_snippet}\n```\n\n"
                "Retrieved Semantic Context from Repository:\n{context_block}",
            ),
        ]
    )

    response = _invoke_groq_with_fallback(
        prompt,
        {
            "file_path": file_path,
            "line_start": line_start,
            "line_end": line_end,
            "severity": severity,
            "category": category,
            "rule_id": rule_id,
            "message": message,
            "code_snippet": code_snippet,
            "context_block": context_block,
        },
        temperature=0.1,
    )

    raw_text = str(response.content)
    explanation = raw_text
    patched_snippet = ""
    unified_diff = ""

    try:
        parsed_json = json.loads(_strip_json_fences(raw_text))
        explanation = str(parsed_json.get("explanation", "")).strip() or raw_text
        patched_snippet = str(parsed_json.get("patched_snippet", "")).strip()
        unified_diff = str(parsed_json.get("unified_diff", "")).strip()
    except json.JSONDecodeError:
        pass

    if patched_snippet and not unified_diff:
        unified_diff = _build_unified_diff(file_path, code_snippet, patched_snippet)

    verified = _verify_patched_code(
        file_path=file_path,
        rule_id=rule_id,
        original_snippet=code_snippet,
        patched_snippet=patched_snippet,
        full_file_source=full_file_source,
    )

    return PatchResult(
        explanation=explanation,
        unified_diff=unified_diff,
        patched_snippet=patched_snippet,
        is_verified=verified,
    )


def answer_codebase_question(
    question: str,
    retrieved_chunks: list[CodeChunk],
    findings_summary: str,
) -> ChatAnswerResult:
    """Answer a natural-language codebase question using FAISS chunks + LangChain + Groq."""
    citations = [
        {
            "file_path": c.file_path,
            "symbol_name": c.symbol_name,
            "start_line": c.start_line,
            "end_line": c.end_line,
        }
        for c in retrieved_chunks
    ]

    if not settings.groq_api_key or settings.groq_api_key.startswith("gsk_your_"):
        if retrieved_chunks:
            locs = ", ".join(f"`{c.file_path}:{c.start_line}-{c.end_line}`" for c in retrieved_chunks)
            return ChatAnswerResult(
                answer=(
                    f"Semantic vector search matched relevant code in {locs}.\n\n"
                    "Set `GROQ_API_KEY` in `backend/.env` to synthesize full natural-language answers via Groq."
                ),
                citations=citations,
            )
        return ChatAnswerResult(
            answer="No matching code chunks were found, and `GROQ_API_KEY` is not configured.",
            citations=[],
        )

    context_block = "\n\n".join(c.content for c in retrieved_chunks) or "No matching code chunks found."

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are CodeAudit AI, a specialized codebase debugger assistant. "
                "Answer ONLY questions about the audited repository, its code, bugs, architecture, or software engineering. "
                "If the user asks an off-topic question unrelated to software or this codebase, politely refuse in 1 sentence and redirect them to codebase debugging.\n\n"
                "RESPONSE FORMAT (STRICT):\n"
                "- Always structure your answer with a short `### Heading` and crisp `- **Label:** detail` bullet points or `1. **Step:** detail` numbered steps.\n"
                "- Keep every bullet concise (1-2 lines). Cite exact file paths and lines like `path/to/file.cpp:10-25`.",
            ),
            (
                "human",
                "AST Audit Summary:\n{findings_summary}\n\n"
                "Retrieved Code Chunks:\n{context_block}\n\n"
                "User Question: {question}",
            ),
        ]
    )

    response = _invoke_groq_with_fallback(
        prompt,
        {
            "findings_summary": findings_summary,
            "context_block": context_block,
            "question": question,
        },
        temperature=0.2,
    )

    answer_text = str(response.content).strip()
    is_platform_help = any(
        kw in question.lower()
        for kw in ("this website", "this app", "this platform", "how this works", "how it works", "what can you do")
    )
    relevant_citations = (
        []
        if is_platform_help
        else [
            c
            for c in citations
            if c["file_path"] in answer_text or c["file_path"].split("/")[-1] in answer_text
        ]
    )

    return ChatAnswerResult(
        answer=answer_text,
        citations=relevant_citations,
    )


@dataclass
class RectifyFileResult:
    """Output of full-file minor & major issue rectification plus post-fix re-audit."""

    summary: str
    rectified_content: str
    unified_diff: str
    remaining_count: int
    is_clean: bool


def rectify_full_file(
    file_path: str,
    language: str,
    file_source: str,
    findings_list: list[dict],
    related_chunks: list[CodeChunk],
) -> RectifyFileResult:
    """Rectify all minor and major issues in a file via LangChain + Groq, then re-audit."""
    if not settings.groq_api_key or settings.groq_api_key.startswith("gsk_your_"):
        raise HTTPException(
            status_code=400,
            detail="GROQ_API_KEY is not configured in backend/.env for AI full-file rectification.",
        )

    findings_text = "\n".join(
        f"- Line {f['line_start']}: [{f['severity']}] {f['rule_id']} ({f['category']}): {f['message']}"
        for f in findings_list
    ) or "No static rules triggered; inspect carefully for any syntax, logic, security, or minor mistakes."

    context_block = "\n\n".join(c.content for c in related_chunks) or "None"

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are CodeAudit AI, a senior polyglot software engineer. "
                "Your job is to completely rectify ALL minor and major issues in the provided source file "
                "(memory leaks, race conditions, security flaws, syntax errors, anti-patterns, unused imports, "
                "bad comparisons, unsafe functions, and leftover debug statements) while preserving intended behavior.\n"
                "Respond ONLY with valid JSON containing exactly these two keys:\n"
                '- "summary": concise bulleted summary of everything rectified.\n'
                '- "rectified_content": the COMPLETE updated source file ready to save.\n'
                "Do not wrap the JSON in extra text.",
            ),
            (
                "human",
                "File: {file_path} (Language: {language})\n\n"
                "Detected Issues:\n{findings_text}\n\n"
                "Related Repo Context:\n{context_block}\n\n"
                "Original Complete File:\n```\n{file_source}\n```",
            ),
        ]
    )

    response = _invoke_groq_with_fallback(
        prompt,
        {
            "file_path": file_path,
            "language": language,
            "findings_text": findings_text,
            "context_block": context_block,
            "file_source": file_source,
        },
        temperature=0.1,
    )

    raw_text = str(response.content)
    summary = "Rectified issues in file."
    rectified_content = file_source

    try:
        parsed_json = json.loads(_strip_json_fences(raw_text))
        summary = str(parsed_json.get("summary", summary)).strip()
        candidate = str(parsed_json.get("rectified_content", "")).strip()
        if candidate:
            rectified_content = candidate + ("\n" if not candidate.endswith("\n") else "")
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"AI returned malformed JSON during rectification: {exc}",
        ) from exc

    unified_diff = _build_unified_diff(file_path, file_source, rectified_content)

    # Re-run AST & static rules to verify whether all issues were cleared
    parsed_after = parse_single_source(file_path, rectified_content)
    remaining = audit_parsed_file(parsed_after) if parsed_after is not None else []
    if parsed_after is not None and parsed_after.parse_errors:
        is_clean = False
    else:
        is_clean = len(remaining) == 0

    return RectifyFileResult(
        summary=summary,
        rectified_content=rectified_content,
        unified_diff=unified_diff,
        remaining_count=len(remaining),
        is_clean=is_clean,
    )


def ask_assistant_bot(
    message: str,
    history: list[dict],
    scan_context: str,
    retrieved_chunks: list[CodeChunk],
) -> ChatAnswerResult:
    """Universal AuditBot assistant supporting platform help and repo-aware debugging."""
    citations = [
        {
            "file_path": c.file_path,
            "symbol_name": c.symbol_name,
            "start_line": c.start_line,
            "end_line": c.end_line,
        }
        for c in retrieved_chunks
    ]

    if not settings.groq_api_key or settings.groq_api_key.startswith("gsk_your_"):
        return ChatAnswerResult(
            answer=(
                "### AuditBot Offline Mode\n"
                "- **Upload / Paste / Scan:** Audit any C++, Python, Java, JS/TS, Go, SQL, or JSON file.\n"
                "- **Rectify & Verify:** Apply individual patches or rectify entire files and confirm 0 remaining errors.\n"
                "- **Enable Groq AI:** Add `GROQ_API_KEY` in `backend/.env` for live conversational answers."
            ),
            citations=citations,
        )

    history_text = "\n".join(
        f"{m.get('role', 'user').upper()}: {m.get('content', '')}" for m in history[-6:]
    ) or "None"
    chunks_text = "\n\n".join(c.content for c in retrieved_chunks) or "No active repository context."

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are AuditBot, the built-in AI assistant for **CodeAudit AI** (this web application).\n\n"
                "ACCURATE ARCHITECTURE FACTS (Use these when explaining how CodeAudit AI works):\n"
                "- **Ingestion:** Users can upload any files, paste snippets, clone a public GitHub URL, open a local folder, or run the Root Mind Exemplar demo.\n"
                "- **AST & Static Analysis:** Uses Tree-sitter (C/C++), Python's built-in `ast` module, plus polyglot static rules for JS/TS, Java, Go, Rust, SQL, JSON, and any text file to catch memory leaks, race conditions, security flaws, syntax errors, and minor anti-patterns.\n"
                "- **Semantic Vector Search (FAISS):** Indexes AST-chunked functions and classes from the user's scanned repository using FastEmbed + FAISS so natural-language queries retrieve relevant cross-file context.\n"
                "- **AI Rectification & Re-Audit:** Uses LangChain + Groq to generate explanations, unified diff patches, or full-file rectifications for minor & major mistakes, then re-runs the AST/static auditor to verify 0 remaining errors.\n"
                "- **Save & Export:** Edit files in the studio, save to local disk (local scans), or export a verified clean ZIP archive. Supports Emerald, Ivory, and Copper themes.\n\n"
                "RESPONSE FORMAT (STRICT):\n"
                "- ALWAYS organize your reply with short `### Section` headings and crisp `- **Point:** explanation` bullet points or numbered steps.\n"
                "- NEVER write long unbroken paragraphs. Keep each bullet short and scannable.\n\n"
                "SCOPE RULES:\n"
                "- ALWAYS answer questions about this website, how CodeAudit AI works, its features, software engineering, bugs, or the active repo.\n"
                "- ONLY refuse topics completely unrelated to software or CodeAudit AI (e.g., cooking recipes like biryani, movies, sports, trivia) in 1-2 short bulleted lines.\n"
                "- Only mention specific files from the active repo if the user is asking about their uploaded/scanned code.",
            ),
            (
                "human",
                "Active Workspace Summary:\n{scan_context}\n\n"
                "Retrieved Code Chunks:\n{chunks_text}\n\n"
                "Recent Conversation:\n{history_text}\n\n"
                "User Message: {message}",
            ),
        ]
    )

    response = _invoke_groq_with_fallback(
        prompt,
        {
            "scan_context": scan_context or "No scan currently open (user may be on landing page).",
            "chunks_text": chunks_text,
            "history_text": history_text,
            "message": message,
        },
        temperature=0.3,
    )

    answer_text = str(response.content).strip()
    is_platform_help = any(
        kw in message.lower()
        for kw in ("this website", "this app", "this platform", "how this works", "how it works", "what can you do")
    )
    relevant_citations = (
        []
        if is_platform_help
        else [
            c
            for c in citations
            if c["file_path"] in answer_text or c["file_path"].split("/")[-1] in answer_text
        ]
    )

    return ChatAnswerResult(
        answer=answer_text,
        citations=relevant_citations,
    )
