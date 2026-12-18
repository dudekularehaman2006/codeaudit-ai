import { useState, type ChangeEvent, type FormEvent } from "react"; // Form state & file input event types
import {
  ClipboardPaste,
  FileUp,
  FolderOpen,
  GitBranch,
  Loader2,
  X,
} from "lucide-react"; // Input tab icons
import type { UploadedFilePayload } from "../types"; // Uploaded file payload shape

interface ScannerModalProps {
  open: boolean; // Controls modal visibility
  scanning: boolean; // True while backend audit request is running
  onClose: () => void; // Closes dialog
  onScanRemote: (sourceType: "sample" | "github" | "local", target: string) => Promise<void>;
  onScanUpload: (
    repoName: string,
    sourceType: "upload" | "paste",
    files: UploadedFilePayload[]
  ) => Promise<void>;
}

type TabKey = "upload" | "paste" | "github" | "local"; // Ingestion mode tabs

/** Multi-source audit modal supporting file uploads, code paste, GitHub URLs, and local paths. */
export function ScannerModal({
  open,
  scanning,
  onClose,
  onScanRemote,
  onScanUpload,
}: ScannerModalProps) {
  const [tab, setTab] = useState<TabKey>("upload"); // Active input tab
  const [projectName, setProjectName] = useState("my-audit-project"); // Display name for uploaded bundle
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFilePayload[]>([]); // Loaded text files
  const [pasteFileName, setPasteFileName] = useState("main.cpp"); // Filename for pasted snippet
  const [pasteCode, setPasteCode] = useState(
    `#include <iostream>\n\nint process(int size) {\n    int* buf = new int[size];\n    if (size <= 0) return -1;\n    buf[0] = 42;\n    delete[] buf;\n    return 0;\n}\n`
  );
  const [githubUrl, setGithubUrl] = useState(""); // Public GitHub repo URL
  const [localPath, setLocalPath] = useState(""); // Local filesystem path
  const [localError, setLocalError] = useState<string | null>(null); // Client-side validation error

  if (!open) return null;

  // Read selected browser files as UTF-8 text, skipping binaries and >1MB assets
  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    setLocalError(null);
    const list = e.target.files;
    if (!list || list.length === 0) return;

    const loaded: UploadedFilePayload[] = [];
    for (const file of Array.from(list)) {
      if (file.size > 1_000_000) continue;
      const text = await file.text();
      if (text.includes("\u0000")) continue;
      const rel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
      loaded.push({ file_path: rel, content: text });
    }
    if (loaded.length === 0) {
      setLocalError("No readable text/code files under 1MB were selected.");
      return;
    }
    setUploadedFiles(loaded);
  };

  // Dispatch selected ingestion mode to backend
  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLocalError(null);

    if (tab === "upload") {
      if (uploadedFiles.length === 0) {
        setLocalError("Please choose one or more code/text files first.");
        return;
      }
      await onScanUpload(projectName.trim() || "uploaded-files", "upload", uploadedFiles);
      onClose();
      return;
    }

    if (tab === "paste") {
      if (!pasteFileName.trim() || !pasteCode.trim()) {
        setLocalError("Enter a filename (e.g. app.py, main.cpp, UserOrderService.java) and code.");
        return;
      }
      await onScanUpload(pasteFileName.trim(), "paste", [
        { file_path: pasteFileName.trim(), content: pasteCode },
      ]);
      onClose();
      return;
    }

    if (tab === "github") {
      if (!githubUrl.trim()) {
        setLocalError("Enter a public GitHub repository URL.");
        return;
      }
      await onScanRemote("github", githubUrl.trim());
      onClose();
      return;
    }

    if (tab === "local") {
      if (!localPath.trim()) {
        setLocalError("Enter a local repository folder path.");
        return;
      }
      await onScanRemote("local", localPath.trim());
      onClose();
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-2xl">
        {/* Modal header */}
        <div className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              New Codebase or File Audit
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
              Supports C++, Python, Java, JS/TS, Go, Rust, SQL, JSON, HTML/CSS &amp; any text file
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Ingestion mode tab bar */}
        <div className="flex flex-wrap gap-1.5 border-b border-[var(--border)] bg-[var(--bg-app)] px-5 py-2.5 text-xs">
          {[
            { id: "upload", label: "Upload Files", icon: FileUp },
            { id: "paste", label: "Paste Code", icon: ClipboardPaste },
            { id: "github", label: "GitHub URL", icon: GitBranch },
            { id: "local", label: "Local Folder", icon: FolderOpen },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setTab(item.id as TabKey);
                  setLocalError(null);
                }}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium transition ${
                  tab === item.id
                    ? "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-text)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}

          <button
            type="button"
            disabled={scanning}
            onClick={async () => {
              await onScanRemote("sample", "");
              onClose();
            }}
            className="ml-auto rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:border-[var(--text-muted)] disabled:opacity-50"
          >
            Run Sample Repo
          </button>
        </div>

        {/* Active tab form */}
        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          {tab === "upload" && (
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                  Project Name
                </label>
                <input
                  type="text"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-2 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
                />
              </div>
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-app)] px-6 py-8 text-center transition hover:border-[var(--text-secondary)]">
                <FileUp className="h-7 w-7 text-[var(--text-secondary)]" />
                <span className="mt-2 text-sm font-medium text-[var(--text-primary)]">
                  Select files (.cpp, .py, .java, .ts, .js, .go, .sql, .json, etc.)
                </span>
                <span className="mt-1 text-xs text-[var(--text-muted)]">
                  Multi-file selection supported · All text/code formats accepted
                </span>
                <input type="file" multiple onChange={handleFileChange} className="hidden" />
              </label>
              {uploadedFiles.length > 0 && (
                <div className="max-h-28 overflow-y-auto rounded-lg border border-[var(--border)] bg-[var(--bg-app)] p-2.5 font-mono text-xs text-emerald-500">
                  Selected {uploadedFiles.length} file(s):{" "}
                  {uploadedFiles.map((f) => f.file_path).join(", ")}
                </div>
              )}
            </div>
          )}

          {tab === "paste" && (
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                  Filename (e.g. `UserOrderService.java`, `engine.cpp`, `app.py`, `api.ts`)
                </label>
                <input
                  type="text"
                  value={pasteFileName}
                  onChange={(e) => setPasteFileName(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-2 font-mono text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                  Source Code
                </label>
                <textarea
                  rows={9}
                  value={pasteCode}
                  onChange={(e) => setPasteCode(e.target.value)}
                  spellCheck={false}
                  className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-code)] p-3 font-mono text-xs leading-relaxed text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
                />
              </div>
            </div>
          )}

          {tab === "github" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                Public GitHub Repository URL
              </label>
              <input
                type="url"
                value={githubUrl}
                onChange={(e) => setGithubUrl(e.target.value)}
                placeholder="https://github.com/owner/repository"
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-2 font-mono text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
              />
              <p className="mt-1.5 text-xs text-[var(--text-muted)]">
                Shallow-cloned cleanly and audited across all non-binary source files.
              </p>
            </div>
          )}

          {tab === "local" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                Local Folder Path (Supports writing rectified files back to disk)
              </label>
              <input
                type="text"
                value={localPath}
                onChange={(e) => setLocalPath(e.target.value)}
                placeholder="C:\Users\...\my-project"
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-2 font-mono text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
              />
            </div>
          )}

          {localError && <p className="text-xs text-rose-500">{localError}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[var(--border)] px-4 py-2 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={scanning}
              className="flex items-center gap-2 rounded-lg bg-[var(--btn-primary-bg)] px-5 py-2 text-xs font-semibold text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
            >
              {scanning && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Run Audit
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
