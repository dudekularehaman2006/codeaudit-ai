import { supabase } from "../lib/supabase"; // Used to attach active Supabase session JWT
import type {
  AssistantMessage,
  ChatMessage,
  Citation,
  FileRectifyResponse,
  FileSaveResponse,
  Finding,
  ScanDetail,
  ScanSummary,
  SourceType,
  UploadedFilePayload,
} from "../types";

// Resolve backend base URL from Vercel/Vite env var, stripping any trailing slash
const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

/** Build JSON headers and attach Supabase Bearer JWT if the user is signed in. */
async function getAuthHeaders(): Promise<Record<string, string>> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (supabase) {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }
  return headers;
}

/** Shared fetch wrapper that parses FastAPI error `detail` fields cleanly. */
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const authHeaders = await getAuthHeaders();
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...authHeaders,
      ...(options.headers || {}),
    },
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // Ignore non-JSON error responses
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

/** Typed REST API methods matching backend/app/api/routes.py endpoints. */
export const api = {
  // Check server health, Demo Mode, and Groq API configuration
  health: () =>
    request<{ status: string; demo_mode: boolean; groq_configured: boolean }>("/health"),

  // Fetch recent audit history list
  listScans: () => request<ScanSummary[]>("/api/scans"),

  // Start sample, GitHub, or local directory scan
  createScan: (source_type: Extract<SourceType, "sample" | "github" | "local">, target = "") =>
    request<ScanDetail>("/api/scans", {
      method: "POST",
      body: JSON.stringify({ source_type, target }),
    }),

  // Start audit from browser-uploaded files or pasted code
  createUploadScan: (
    repo_name: string,
    source_type: "upload" | "paste",
    files: UploadedFilePayload[]
  ) =>
    request<ScanDetail>("/api/scans/upload", {
      method: "POST",
      body: JSON.stringify({ repo_name, source_type, files }),
    }),

  // Load full scan details (findings, files, chat history)
  getScan: (scanId: string) => request<ScanDetail>(`/api/scans/${scanId}`),

  // Delete scan and its FAISS cache
  deleteScan: (scanId: string) =>
    request<void>(`/api/scans/${scanId}`, { method: "DELETE" }),

  // Ask Groq + LangChain to explain a finding and propose an AST-verified patch
  generateFix: (findingId: string) =>
    request<Finding>(`/api/findings/${findingId}/fix`, { method: "POST" }),

  // Apply generated patch into stored source file and re-audit
  applyFindingFix: (findingId: string) =>
    request<ScanDetail>(`/api/findings/${findingId}/apply`, { method: "POST" }),

  // Save manual edits from the Code Studio editor and re-audit immediately
  saveFile: (scanId: string, file_path: string, content: string) =>
    request<FileSaveResponse>(`/api/scans/${scanId}/files`, {
      method: "PUT",
      body: JSON.stringify({ file_path, content }),
    }),

  // Rectify all minor and major mistakes in one file via Groq AI and re-audit
  rectifyFile: (scanId: string, file_path: string) =>
    request<FileRectifyResponse>(`/api/scans/${scanId}/files/rectify`, {
      method: "POST",
      body: JSON.stringify({ file_path }),
    }),

  // Write rectified files back to disk (for Local Directory scans)
  saveScanToDisk: (scanId: string) =>
    request<{ saved_files: number; target_dir: string }>(`/api/scans/${scanId}/save-disk`, {
      method: "POST",
    }),

  // Direct download URL for the rectified project .zip archive
  downloadZipUrl: (scanId: string) => `${API_BASE}/api/scans/${scanId}/download`,

  // Send a natural-language codebase question to RAG Q&A
  sendChat: (scanId: string, question: string) =>
    request<ChatMessage>(`/api/scans/${scanId}/chat`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  // Send a message to the floating AuditBot assistant
  askAssistant: (message: string, scan_id: string | null, history: AssistantMessage[]) =>
    request<{ reply: string; citations: Citation[] }>("/api/assistant", {
      method: "POST",
      body: JSON.stringify({
        message,
        scan_id,
        history: history.map((h) => ({ role: h.role, content: h.content })),
      }),
    }),
};
