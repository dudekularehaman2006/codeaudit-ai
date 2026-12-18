// Supported repository/file ingestion modes
export type SourceType = "sample" | "github" | "local" | "upload" | "paste";

// Static/AST finding priority tiers
export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";

// Individual bug or anti-pattern finding returned by FastAPI
export interface Finding {
  id: string;                      // Finding UUID
  scan_id: string;                 // Parent scan UUID
  file_path: string;               // Relative path inside audited project
  line_start: number;              // Starting line number
  line_end: number;                // Ending line number
  severity: Severity | string;     // CRITICAL | HIGH | MEDIUM | LOW
  category: string;                // Memory Leak | Race Condition | Anti-Pattern | Security | etc.
  rule_id: string;                 // Rule code (e.g. MEM002, PY001)
  message: string;                 // Human-readable issue explanation
  code_snippet: string;            // Original flagged source snippet
  ai_explanation: string | null;   // Groq root-cause analysis (after generating fix)
  suggested_patch: string | null;  // Unified diff text
  patched_snippet: string | null;  // Replacement snippet for 1-click apply
  is_verified: boolean;            // True if AST re-parse verified syntax & rule resolution
  is_resolved: boolean;            // True once applied/rectified and cleared on re-audit
}

// Source symbol reference returned alongside RAG or AuditBot answers
export interface Citation {
  file_path: string;    // File path containing cited symbol
  symbol_name: string;  // Function, class, or module name
  start_line: number;   // Symbol start line
  end_line: number;     // Symbol end line
}

// Persisted message inside Codebase Semantic Q&A
export interface ChatMessage {
  id: string;
  scan_id: string;
  role: "user" | "assistant" | string;
  content: string;
  citations: Citation[];
  created_at: string;
}

// Stored file content and language metadata used by the File Explorer & Editor
export interface RepoFile {
  file_path: string;
  language: string;
  content: string;
}

// Aggregate audit summary metrics for history dropdown & KPI strip
export interface ScanSummary {
  id: string;
  repo_name: string;
  repo_source: string;
  source_type: SourceType | string;
  total_files: number;
  total_findings: number;      // Count of currently open (unresolved) issues
  resolved_findings: number;   // Count of rectified issues
  memory_leaks: number;
  race_conditions: number;
  anti_patterns: number;
  created_at: string;
}

// Complete scan payload loaded into the Workbench
export interface ScanDetail extends ScanSummary {
  findings: Finding[];
  chat_messages: ChatMessage[];
  files: RepoFile[];
}

// Single file payload sent to POST /api/scans/upload
export interface UploadedFilePayload {
  file_path: string;
  content: string;
}

// Response returned after AI full-file rectification
export interface FileRectifyResponse {
  scan: ScanDetail;
  summary: string;
  unified_diff: string;
  remaining_count: number;
  is_clean: boolean;
}

// Response returned after saving manual edits and re-auditing
export interface FileSaveResponse {
  scan: ScanDetail;
  remaining_count: number;
  is_clean: boolean;
}

// In-memory message object used by the floating AuditBot drawer
export interface AssistantMessage {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
}
