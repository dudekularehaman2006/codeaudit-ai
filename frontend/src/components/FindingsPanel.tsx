import { useState } from "react"; // Tracks active sidebar tab ("issues" vs "files")
import { CheckCircle2, FileCode2 } from "lucide-react"; // Status & file tree icons
import type { Finding, RepoFile } from "../types"; // Finding & RepoFile schemas

interface FindingsPanelProps {
  findings: Finding[];
  files: RepoFile[];
  selectedFindingId: string | null;
  selectedFilePath: string | null;
  categoryFilter: string;
  severityFilter: string;
  statusFilter: "OPEN" | "RESOLVED" | "ALL";
  onCategoryChange: (cat: string) => void;
  onSeverityChange: (sev: string) => void;
  onStatusChange: (status: "OPEN" | "RESOLVED" | "ALL") => void;
  onSelectFinding: (finding: Finding) => void;
  onSelectFile: (filePath: string) => void;
}

// Badge color mappings by severity level
const SEVERITY_STYLES: Record<string, string> = {
  CRITICAL: "bg-rose-500/15 text-rose-500 border-rose-500/35",
  HIGH: "bg-amber-500/15 text-amber-500 border-amber-500/35",
  MEDIUM: "bg-zinc-500/15 text-[var(--text-secondary)] border-[var(--border-strong)]",
  LOW: "bg-zinc-500/10 text-[var(--text-muted)] border-[var(--border)]",
};

/** Left workbench sidebar providing filterable Issue cards and the File Health Explorer. */
export function FindingsPanel({
  findings,
  files,
  selectedFindingId,
  selectedFilePath,
  categoryFilter,
  severityFilter,
  statusFilter,
  onCategoryChange,
  onSeverityChange,
  onStatusChange,
  onSelectFinding,
  onSelectFile,
}: FindingsPanelProps) {
  const [sidebarTab, setSidebarTab] = useState<"issues" | "files">("issues"); // Active sidebar tab
  const categories = Array.from(new Set(findings.map((f) => f.category))); // Dynamic category filter options

  // Apply status, category, and severity filters
  const filtered = findings.filter((f) => {
    const matchStatus =
      statusFilter === "ALL" ||
      (statusFilter === "OPEN" && !f.is_resolved) ||
      (statusFilter === "RESOLVED" && f.is_resolved);
    const matchCat = categoryFilter === "ALL" || f.category === categoryFilter;
    const matchSev = severityFilter === "ALL" || f.severity === severityFilter;
    return matchStatus && matchCat && matchSev;
  });

  return (
    <div className="flex h-[710px] flex-col rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
      {/* Sidebar tabs & filter dropdowns */}
      <div className="border-b border-[var(--border)] p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex rounded-lg border border-[var(--border)] bg-[var(--bg-app)] p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setSidebarTab("issues")}
              className={`rounded-md px-3 py-1 font-semibold transition ${
                sidebarTab === "issues"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Issues ({filtered.length})
            </button>
            <button
              type="button"
              onClick={() => setSidebarTab("files")}
              className={`rounded-md px-3 py-1 font-semibold transition ${
                sidebarTab === "files"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Files ({files.length})
            </button>
          </div>
        </div>

        {sidebarTab === "issues" && (
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            <select
              value={statusFilter}
              onChange={(e) => onStatusChange(e.target.value as "OPEN" | "RESOLVED" | "ALL")}
              aria-label="Filter by status"
              className="rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-2 py-1 text-xs text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
            >
              <option value="OPEN">Open Issues</option>
              <option value="RESOLVED">Rectified</option>
              <option value="ALL">All Statuses</option>
            </select>

            <select
              value={categoryFilter}
              onChange={(e) => onCategoryChange(e.target.value)}
              aria-label="Filter by category"
              className="rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-2 py-1 text-xs text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
            >
              <option value="ALL">All Categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>

            <select
              value={severityFilter}
              onChange={(e) => onSeverityChange(e.target.value)}
              aria-label="Filter by severity"
              className="rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-2 py-1 text-xs text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
            >
              <option value="ALL">All Severities</option>
              <option value="CRITICAL">CRITICAL</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
          </div>
        )}
      </div>

      {/* Scrollable issue cards or file health explorer */}
      <div className="flex-1 space-y-2 overflow-y-auto p-3">
        {sidebarTab === "issues" ? (
          filtered.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center p-4 text-center">
              <CheckCircle2 className="h-8 w-8 text-emerald-500" />
              <p className="mt-2 text-xs font-semibold text-emerald-500">
                {statusFilter === "OPEN" ? "All Clear — 0 Open Issues" : "No matching issues"}
              </p>
              <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                Switch filter to Rectified or Files to inspect clean code.
              </p>
            </div>
          ) : (
            filtered.map((finding) => {
              const isSelected = finding.id === selectedFindingId;
              const sevClass = SEVERITY_STYLES[finding.severity] ?? SEVERITY_STYLES.LOW;

              return (
                <button
                  key={finding.id}
                  type="button"
                  onClick={() => onSelectFinding(finding)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    isSelected
                      ? "border-[var(--border-strong)] bg-[var(--bg-elevated)] shadow-sm"
                      : "border-[var(--border)] bg-[var(--bg-app)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-elevated)]/60"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${sevClass}`}
                      >
                        {finding.severity}
                      </span>
                      <span className="rounded border border-[var(--border)] bg-[var(--bg-surface)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]">
                        {finding.category}
                      </span>
                      <span className="font-mono text-[10px] text-[var(--text-muted)]">
                        {finding.rule_id}
                      </span>
                    </div>

                    {finding.is_resolved ? (
                      <span className="flex items-center gap-1 text-[10px] font-semibold text-emerald-500">
                        <CheckCircle2 className="h-3 w-3" />
                        Rectified
                      </span>
                    ) : finding.is_verified ? (
                      <span className="flex items-center gap-1 text-[10px] font-medium text-emerald-500">
                        <CheckCircle2 className="h-3 w-3" />
                        Verified
                      </span>
                    ) : null}
                  </div>

                  <p className="mt-1.5 font-mono text-xs font-medium text-[var(--text-primary)]">
                    {finding.file_path}:{finding.line_start}
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">
                    {finding.message}
                  </p>
                </button>
              );
            })
          )
        ) : (
          files.map((file) => {
            const openInFile = findings.filter(
              (f) => f.file_path === file.file_path && !f.is_resolved
            ).length;
            const isSelected = file.file_path === selectedFilePath;

            return (
              <button
                key={file.file_path}
                type="button"
                onClick={() => onSelectFile(file.file_path)}
                className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-left transition ${
                  isSelected
                    ? "border-[var(--border-strong)] bg-[var(--bg-elevated)]"
                    : "border-[var(--border)] bg-[var(--bg-app)] hover:border-[var(--border-strong)]"
                }`}
              >
                <div className="flex min-w-0 items-center gap-2">
                  <FileCode2 className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                  <div className="min-w-0">
                    <p className="truncate font-mono text-xs text-[var(--text-primary)]">
                      {file.file_path}
                    </p>
                    <p className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                      {file.language}
                    </p>
                  </div>
                </div>

                {openInFile === 0 ? (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-500">
                    <CheckCircle2 className="h-3 w-3" />
                    Clean
                  </span>
                ) : (
                  <span className="shrink-0 rounded-md border border-rose-500/35 bg-rose-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-500">
                    {openInFile} open
                  </span>
                )}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
