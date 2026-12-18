import { useEffect, useState } from "react"; // Tracks studio tab, clipboard toast, and draft file buffer
import {
  Check,
  CheckCircle2,
  Code2,
  Copy,
  Download,
  Loader2,
  Save,
  Wand2,
} from "lucide-react"; // Studio action icons
import type { Finding, RepoFile } from "../types"; // Finding & RepoFile schemas
import { StructuredMessage } from "./StructuredMessage"; // Renders structured AI root-cause analysis

interface PatchViewerProps {
  finding: Finding | null;
  activeFile: RepoFile | null;
  fileOpenFindings: Finding[];
  fixing: boolean;
  applying: boolean;
  rectifyingFile: boolean;
  savingFile: boolean;
  rectifySummary: { summary: string; diff: string; isClean: boolean; remaining: number } | null;
  onGenerateFix: (findingId: string) => void;
  onApplyFix: (findingId: string) => void;
  onRectifyFile: (filePath: string) => void;
  onSaveFile: (filePath: string, content: string) => void;
}

/** Dual-mode Code Studio for inspecting single issue diffs and editing/rectifying complete files. */
export function PatchViewer({
  finding,
  activeFile,
  fileOpenFindings,
  fixing,
  applying,
  rectifyingFile,
  savingFile,
  rectifySummary,
  onGenerateFix,
  onApplyFix,
  onRectifyFile,
  onSaveFile,
}: PatchViewerProps) {
  const [studioTab, setStudioTab] = useState<"patch" | "editor">("patch"); // Active studio tab
  const [copied, setCopied] = useState(false); // Clipboard confirmation state
  const [draftContent, setDraftContent] = useState(""); // Editable buffer synced to activeFile

  // Sync editor buffer whenever the user selects a different file or rectification updates content
  useEffect(() => {
    if (activeFile) {
      setDraftContent(activeFile.content);
    }
  }, [activeFile]);

  // Copy proposed unified diff or snippet to clipboard
  const copyPatch = async () => {
    const text = finding?.suggested_patch || finding?.patched_snippet || rectifySummary?.diff || "";
    if (!text) return;
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  // Trigger browser download of the currently edited/rectified single file
  const downloadSingleFile = () => {
    if (!activeFile) return;
    const blob = new Blob([draftContent], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = activeFile.file_path.split("/").pop() || "rectified.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  const isDirty = activeFile ? draftContent !== activeFile.content : false; // True when editor has unsaved edits

  return (
    <div className="flex flex-col rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
      {/* Studio Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] px-4 py-2.5">
        <div className="flex items-center gap-3">
          <div className="flex rounded-lg border border-[var(--border)] bg-[var(--bg-app)] p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setStudioTab("patch")}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                studioTab === "patch"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Issue &amp; Diff
            </button>
            <button
              type="button"
              onClick={() => setStudioTab("editor")}
              className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition ${
                studioTab === "editor"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Code2 className="h-3.5 w-3.5" />
              File Editor &amp; Rectify
            </button>
          </div>

          {activeFile && (
            <span className="hidden font-mono text-xs text-[var(--text-secondary)] sm:inline-block">
              {activeFile.file_path}
            </span>
          )}
        </div>

        {/* File health badge or 1-click Rectify All button */}
        {activeFile && (
          <div className="flex flex-wrap items-center gap-2">
            {fileOpenFindings.length === 0 ? (
              <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-emerald-500">
                <CheckCircle2 className="h-3.5 w-3.5" />0 issues · Clean
              </span>
            ) : (
              <button
                type="button"
                disabled={rectifyingFile}
                onClick={() => onRectifyFile(activeFile.file_path)}
                className="flex items-center gap-1.5 rounded-lg bg-[var(--btn-primary-bg)] px-3 py-1.5 text-xs font-semibold text-[var(--btn-primary-text)] transition hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
              >
                {rectifyingFile ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Wand2 className="h-3.5 w-3.5" />
                )}
                Rectify All in File ({fileOpenFindings.length})
              </button>
            )}
          </div>
        )}
      </div>

      {/* Studio Body */}
      {studioTab === "patch" ? (
        !finding ? (
          <div className="flex h-[320px] flex-col items-center justify-center p-6 text-center text-sm text-[var(--text-secondary)]">
            <CheckCircle2 className="h-8 w-8 text-emerald-500" />
            <p className="mt-2 font-medium text-[var(--text-primary)]">
              {activeFile
                ? `No open issue selected for ${activeFile.file_path}`
                : "Select an issue or file from the left panel"}
            </p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Switch to <strong>File Editor &amp; Rectify</strong> to inspect, edit, or download the
              full source file.
            </p>
          </div>
        ) : (
          <div className="max-h-[340px] space-y-3 overflow-y-auto p-4">
            {/* Finding metadata & Generate/Apply buttons */}
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-[var(--text-primary)]">
                    {finding.file_path} (L{finding.line_start}–L{finding.line_end})
                  </span>
                  <span className="rounded border border-[var(--border)] bg-[var(--bg-elevated)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                    {finding.rule_id}
                  </span>
                  {finding.is_resolved && (
                    <span className="flex items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-semibold text-emerald-500">
                      <CheckCircle2 className="h-3 w-3" />
                      Rectified &amp; Saved
                    </span>
                  )}
                  {!finding.is_resolved && finding.is_verified && (
                    <span className="flex items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-500">
                      <CheckCircle2 className="h-3 w-3" />
                      AST Re-Verified
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">{finding.message}</p>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={fixing}
                  onClick={() => onGenerateFix(finding.id)}
                  className="flex items-center gap-1.5 rounded-lg bg-[var(--btn-primary-bg)] px-3 py-1.5 text-xs font-semibold text-[var(--btn-primary-text)] transition hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
                >
                  {fixing && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  {finding.ai_explanation ? "Regenerate Patch" : "Generate AI Fix"}
                </button>

                {finding.patched_snippet && !finding.is_resolved && (
                  <button
                    type="button"
                    disabled={applying}
                    onClick={() => onApplyFix(finding.id)}
                    className="flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-500 transition hover:bg-emerald-500/25 disabled:opacity-50"
                  >
                    {applying ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Check className="h-3.5 w-3.5" />
                    )}
                    Apply &amp; Re-Audit
                  </button>
                )}
              </div>
            </div>

            {/* Flagged code snippet */}
            <div>
              <p className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Flagged Context
              </p>
              <pre className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--bg-code)] p-3 font-mono text-xs leading-relaxed text-[var(--text-primary)]">
                {finding.code_snippet}
              </pre>
            </div>

            {/* Groq AI root-cause explanation */}
            {finding.ai_explanation && (
              <div className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-3">
                <p className="mb-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Root-Cause Analysis
                </p>
                <StructuredMessage content={finding.ai_explanation} />
              </div>
            )}

            {/* Colorized unified diff patch */}
            {(finding.suggested_patch || finding.patched_snippet) && (
              <div>
                <div className="mb-1 flex items-center justify-between">
                  <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-500">
                    Proposed Patch Diff
                  </p>
                  <button
                    type="button"
                    onClick={copyPatch}
                    className="flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--bg-elevated)] px-2 py-0.5 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  >
                    {copied ? (
                      <Check className="h-3 w-3 text-emerald-500" />
                    ) : (
                      <Copy className="h-3 w-3" />
                    )}
                    {copied ? "Copied" : "Copy Diff"}
                  </button>
                </div>
                <pre className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--bg-code)] p-3 font-mono text-xs leading-relaxed">
                  {(finding.suggested_patch || finding.patched_snippet || "")
                    .split("\n")
                    .map((line, i) => {
                      const color = line.startsWith("+")
                        ? "bg-emerald-500/10 text-emerald-500"
                        : line.startsWith("-")
                          ? "bg-rose-500/10 text-rose-500"
                          : line.startsWith("@@")
                            ? "text-[var(--text-muted)]"
                            : "text-[var(--text-secondary)]";
                      return (
                        <div key={i} className={`px-1 ${color}`}>
                          {line || " "}
                        </div>
                      );
                    })}
                </pre>
              </div>
            )}
          </div>
        )
      ) : !activeFile ? (
        <div className="flex h-[320px] items-center justify-center p-6 text-sm text-[var(--text-muted)]">
          Select a file from Files or Issues to edit and rectify.
        </div>
      ) : (
        <div className="space-y-3 p-4">
          {/* Post-rectification verification summary */}
          {rectifySummary && (
            <div
              className={`rounded-lg border p-3 text-xs ${
                rectifySummary.isClean
                  ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-500"
                  : "border-amber-500/35 bg-amber-500/10 text-amber-500"
              }`}
            >
              <p className="font-semibold">
                {rectifySummary.isClean
                  ? "All Minor & Major Mistakes Rectified — 0 Remaining Issues"
                  : `Rectification applied (${rectifySummary.remaining} issue(s) remaining)`}
              </p>
              <p className="mt-1 whitespace-pre-wrap text-[var(--text-secondary)]">
                {rectifySummary.summary}
              </p>
            </div>
          )}

          {/* Inline list of remaining errors in the active file */}
          {fileOpenFindings.length > 0 && (
            <div className="max-h-24 space-y-1 overflow-y-auto rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs">
              {fileOpenFindings.map((f) => (
                <div key={f.id} className="flex items-start gap-2 text-rose-400">
                  <span className="shrink-0 font-mono text-[10px] font-semibold">
                    L{f.line_start} [{f.rule_id}]
                  </span>
                  <span>{f.message}</span>
                </div>
              ))}
            </div>
          )}

          {/* Complete editable source code textarea */}
          <textarea
            rows={11}
            value={draftContent}
            onChange={(e) => setDraftContent(e.target.value)}
            spellCheck={false}
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-code)] p-3 font-mono text-xs leading-relaxed text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
          />

          {/* Save, Re-Audit, and Single-File Download footer */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] text-[var(--text-muted)]">
              {isDirty ? "Unsaved changes — click Save & Re-Audit to verify" : "Synced with workspace"}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={downloadSingleFile}
                className="flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--border-strong)]"
              >
                <Download className="h-3.5 w-3.5" />
                Download File
              </button>
              <button
                type="button"
                disabled={savingFile}
                onClick={() => onSaveFile(activeFile.file_path, draftContent)}
                className="flex items-center gap-1.5 rounded-lg bg-[var(--btn-primary-bg)] px-3.5 py-1.5 text-xs font-semibold text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
              >
                {savingFile ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Save className="h-3.5 w-3.5" />
                )}
                Save &amp; Re-Audit
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
