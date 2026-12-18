import { useCallback, useEffect, useState } from "react"; // React state & lifecycle hooks
import { CheckCircle2, Download } from "lucide-react"; // All-clear banner icons
import { api } from "./api/client"; // Typed FastAPI client
import { AuditBotWidget } from "./components/AuditBotWidget"; // Floating AI assistant
import { AuthModal } from "./components/AuthModal"; // Supabase login modal
import { CodebaseChat } from "./components/CodebaseChat"; // RAG codebase Q&A panel
import { FindingsPanel } from "./components/FindingsPanel"; // Left Issues & Files sidebar
import { LandingHero } from "./components/LandingHero"; // DevSecOps console intro view
import { PatchViewer } from "./components/PatchViewer"; // Right-top Issue/Diff & File Editor studio
import { ScannerModal } from "./components/ScannerModal"; // Upload/Paste/GitHub/Local input modal
import { SummaryStats } from "./components/SummaryStats"; // Top KPI counter strip
import { TopBar, type AppTheme } from "./components/TopBar"; // Sticky top navbar & theme type
import { isSupabaseConfigured, supabase } from "./lib/supabase"; // Supabase Auth SDK
import type { Finding, ScanDetail, ScanSummary, UploadedFilePayload } from "./types"; // Shared models

const THEME_STORAGE_KEY = "codeaudit_theme"; // localStorage key persisting chosen theme

/** Read persisted theme preference from localStorage, defaulting to Carbon Emerald. */
function getInitialTheme(): AppTheme {
  const saved = localStorage.getItem(THEME_STORAGE_KEY);
  if (saved === "emerald" || saved === "ivory" || saved === "copper") {
    return saved;
  }
  return "emerald";
}

/** Root application component coordinating navigation, themes, audits, rectification, and chat. */
export default function App() {
  const [theme, setTheme] = useState<AppTheme>(getInitialTheme); // Active UI theme
  const [view, setView] = useState<"landing" | "workbench">("landing"); // Active screen view
  const [scans, setScans] = useState<ScanSummary[]>([]); // Scan history list
  const [activeScan, setActiveScan] = useState<ScanDetail | null>(null); // Currently open scan
  const [selectedFinding, setSelectedFinding] = useState<Finding | null>(null); // Selected issue card
  const [selectedFilePath, setSelectedFilePath] = useState<string | null>(null); // Selected file in studio

  // Left sidebar filter controls
  const [statusFilter, setStatusFilter] = useState<"OPEN" | "RESOLVED" | "ALL">("OPEN");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");

  // Async loading flags for network actions
  const [scannerOpen, setScannerOpen] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [fixing, setFixing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [rectifyingFile, setRectifyingFile] = useState(false);
  const [savingFile, setSavingFile] = useState(false);
  const [savingDisk, setSavingDisk] = useState(false);
  const [chatSending, setChatSending] = useState(false);

  // Full-file rectification result banner state
  const [rectifySummary, setRectifySummary] = useState<{
    summary: string;
    diff: string;
    isClean: boolean;
    remaining: number;
  } | null>(null);
  const [notice, setNotice] = useState<string | null>(null); // Success toast banner
  const [error, setError] = useState<string | null>(null); // Error toast banner
  const [groqConfigured, setGroqConfigured] = useState<boolean | null>(null); // Backend Groq status

  const [authOpen, setAuthOpen] = useState(false); // Auth modal state
  const [userEmail, setUserEmail] = useState<string | null>(null); // Signed-in Supabase email

  // Apply selected theme attribute to <html> and persist across reloads
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  }, [theme]);

  // Helper that synchronizes active scan, initial selected finding, and active file path
  const applyScanToState = useCallback((detail: ScanDetail) => {
    setActiveScan(detail);
    const firstOpen = detail.findings.find((f) => !f.is_resolved) ?? detail.findings[0] ?? null;
    setSelectedFinding(firstOpen);
    setSelectedFilePath(firstOpen?.file_path ?? detail.files[0]?.file_path ?? null);
    setRectifySummary(null);
  }, []);

  // Fetch scan history list and load the most recent (or specified) scan
  const refreshScans = useCallback(
    async (selectId?: string) => {
      try {
        const list = await api.listScans();
        setScans(list);
        const targetId = selectId ?? list[0]?.id;
        if (targetId) {
          const detail = await api.getScan(targetId);
          applyScanToState(detail);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to connect to backend API.");
      }
    },
    [applyScanToState]
  );

  // Check backend health & subscribe to Supabase auth changes on mount
  useEffect(() => {
    api
      .health()
      .then((h) => setGroqConfigured(h.groq_configured))
      .catch(() => setGroqConfigured(null));

    if (supabase) {
      supabase.auth.getSession().then(({ data }) => {
        setUserEmail(data.session?.user?.email ?? null);
      });
      const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
        setUserEmail(session?.user?.email ?? null);
      });
      return () => sub.subscription.unsubscribe();
    }
    return undefined;
  }, []);

  // Load initial scans once on mount
  useEffect(() => {
    refreshScans();
  }, [refreshScans]);

  // Trigger sample, GitHub URL, or local folder scan
  const handleRunRemoteScan = async (
    sourceType: "sample" | "github" | "local",
    target: string
  ) => {
    setScanning(true);
    setError(null);
    setNotice(null);
    try {
      const detail = await api.createScan(sourceType, target);
      applyScanToState(detail);
      setStatusFilter("OPEN");
      setCategoryFilter("ALL");
      setSeverityFilter("ALL");
      setView("workbench");
      const list = await api.listScans();
      setScans(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scan failed.");
    } finally {
      setScanning(false);
    }
  };

  // Trigger uploaded file bundle or pasted snippet audit
  const handleRunUploadScan = async (
    repoName: string,
    sourceType: "upload" | "paste",
    files: UploadedFilePayload[]
  ) => {
    setScanning(true);
    setError(null);
    setNotice(null);
    try {
      const detail = await api.createUploadScan(repoName, sourceType, files);
      applyScanToState(detail);
      setStatusFilter("OPEN");
      setCategoryFilter("ALL");
      setSeverityFilter("ALL");
      setView("workbench");
      const list = await api.listScans();
      setScans(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload audit failed.");
    } finally {
      setScanning(false);
    }
  };

  // Switch active scan from history dropdown
  const handleSelectScan = async (scanId: string) => {
    setError(null);
    setNotice(null);
    try {
      const detail = await api.getScan(scanId);
      applyScanToState(detail);
      setView("workbench");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load scan.");
    }
  };

  // Select a finding card and focus its file in the studio
  const handleSelectFinding = (finding: Finding) => {
    setSelectedFinding(finding);
    setSelectedFilePath(finding.file_path);
    setRectifySummary(null);
  };

  // Select a file from the Files tree and highlight its first open finding
  const handleSelectFile = (filePath: string) => {
    setSelectedFilePath(filePath);
    setRectifySummary(null);
    if (!activeScan) return;
    const matching =
      activeScan.findings.find((f) => f.file_path === filePath && !f.is_resolved) ??
      activeScan.findings.find((f) => f.file_path === filePath) ??
      null;
    setSelectedFinding(matching);
  };

  // Generate AI explanation + AST-verified patch for one finding
  const handleGenerateFix = async (findingId: string) => {
    if (!activeScan) return;
    setFixing(true);
    setError(null);
    try {
      const updated = await api.generateFix(findingId);
      setSelectedFinding(updated);
      setActiveScan({
        ...activeScan,
        findings: activeScan.findings.map((f) => (f.id === updated.id ? updated : f)),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Patch generation failed.");
    } finally {
      setFixing(false);
    }
  };

  // Apply generated snippet into the stored file and re-audit
  const handleApplyFix = async (findingId: string) => {
    if (!activeScan) return;
    setApplying(true);
    setError(null);
    setNotice(null);
    try {
      const updatedScan = await api.applyFindingFix(findingId);
      applyScanToState(updatedScan);
      const list = await api.listScans();
      setScans(list);
      setNotice("Patch applied and file re-audited cleanly.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to apply patch.");
    } finally {
      setApplying(false);
    }
  };

  // Rectify all minor & major mistakes in an entire file via Groq AI and re-audit
  const handleRectifyFile = async (filePath: string) => {
    if (!activeScan) return;
    setRectifyingFile(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.rectifyFile(activeScan.id, filePath);
      applyScanToState(res.scan);
      setSelectedFilePath(filePath);
      setRectifySummary({
        summary: res.summary,
        diff: res.unified_diff,
        isClean: res.is_clean,
        remaining: res.remaining_count,
      });
      const list = await api.listScans();
      setScans(list);
      setNotice(
        res.is_clean
          ? `${filePath} rectified completely — 0 remaining issues.`
          : `${filePath} rectified (${res.remaining_count} remaining issue(s)).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Full-file rectification failed.");
    } finally {
      setRectifyingFile(false);
    }
  };

  // Save manual edits from the Code Studio editor and re-audit
  const handleSaveFile = async (filePath: string, content: string) => {
    if (!activeScan) return;
    setSavingFile(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.saveFile(activeScan.id, filePath, content);
      applyScanToState(res.scan);
      setSelectedFilePath(filePath);
      const list = await api.listScans();
      setScans(list);
      setNotice(
        res.is_clean
          ? `Saved ${filePath} & re-audited: 0 issues remaining.`
          : `Saved ${filePath} (${res.remaining_count} open issue(s) remaining).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save file.");
    } finally {
      setSavingFile(false);
    }
  };

  // Write rectified files back to disk for local directory scans
  const handleSaveToDisk = async () => {
    if (!activeScan) return;
    setSavingDisk(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.saveScanToDisk(activeScan.id);
      setNotice(`Saved ${res.saved_files} rectified file(s) back to ${res.target_dir}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to write files to local disk.");
    } finally {
      setSavingDisk(false);
    }
  };

  // Send a natural-language question to Codebase Semantic Q&A with optimistic UI update
  const handleSendChat = async (question: string) => {
    if (!activeScan) return;
    setChatSending(true);
    setError(null);
    const optimisticUserMsg = {
      id: `temp-${Date.now()}`,
      scan_id: activeScan.id,
      role: "user",
      content: question,
      citations: [],
      created_at: new Date().toISOString(),
    };
    setActiveScan((prev) =>
      prev ? { ...prev, chat_messages: [...prev.chat_messages, optimisticUserMsg] } : prev
    );

    try {
      const aiMsg = await api.sendChat(activeScan.id, question);
      setActiveScan((prev) =>
        prev ? { ...prev, chat_messages: [...prev.chat_messages, aiMsg] } : prev
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chat request failed.");
    } finally {
      setChatSending(false);
    }
  };

  // Sign out of Supabase session
  const handleSignOut = async () => {
    if (supabase) {
      await supabase.auth.signOut();
      setUserEmail(null);
    }
  };

  // Resolve currently focused RepoFile and its unresolved findings
  const activeFile =
    activeScan?.files.find((f) => f.file_path === selectedFilePath) ??
    activeScan?.files[0] ??
    null;

  const fileOpenFindings =
    activeScan && activeFile
      ? activeScan.findings.filter(
          (f) => f.file_path === activeFile.file_path && !f.is_resolved
        )
      : [];

  return (
    <div className="min-h-screen bg-[var(--bg-app)] text-[var(--text-primary)]">
      {/* Persistent top navigation & theme switcher */}
      <TopBar
        view={view}
        theme={theme}
        scans={scans}
        activeScan={activeScan}
        scanning={scanning}
        savingDisk={savingDisk}
        userEmail={userEmail}
        supabaseEnabled={isSupabaseConfigured}
        groqConfigured={groqConfigured}
        downloadUrl={activeScan ? api.downloadZipUrl(activeScan.id) : null}
        onChangeTheme={setTheme}
        onSetView={setView}
        onOpenScanner={() => setScannerOpen(true)}
        onRunDemo={() => handleRunRemoteScan("sample", "")}
        onSelectScan={handleSelectScan}
        onSaveToDisk={handleSaveToDisk}
        onOpenAuth={() => setAuthOpen(true)}
        onSignOut={handleSignOut}
      />

      {/* Error feedback banner */}
      {error && (
        <div className="mx-auto mt-3 max-w-[1460px] px-4">
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-500">
            {error}
          </div>
        </div>
      )}

      {/* Success / verification toast banner */}
      {notice && (
        <div className="mx-auto mt-3 max-w-[1460px] px-4">
          <div className="flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-500">
            <CheckCircle2 className="h-4 w-4" />
            <span>{notice}</span>
          </div>
        </div>
      )}

      {/* Switch between DevSecOps Console Intro and Full Audit Workbench */}
      {view === "landing" ? (
        <LandingHero
          hasSavedScans={scans.length > 0 && activeScan !== null}
          scanning={scanning}
          onGetStarted={() => setScannerOpen(true)}
          onRunDemo={() => handleRunRemoteScan("sample", "")}
          onOpenWorkbench={() => setView("workbench")}
        />
      ) : (
        <main className="mx-auto max-w-[1460px] space-y-4 px-4 py-4">
          {!activeScan ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] px-6 py-20 text-center">
              <h2 className="text-base font-semibold text-[var(--text-primary)]">
                No Active Audit Selected
              </h2>
              <p className="mt-1.5 max-w-md text-xs text-[var(--text-secondary)]">
                Upload any file, paste code, enter a GitHub URL, or run the Root Mind Exemplar
                sample repository.
              </p>
              <button
                type="button"
                onClick={() => setScannerOpen(true)}
                className="mt-5 rounded-lg bg-[var(--btn-primary-bg)] px-4 py-2 text-xs font-semibold text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)]"
              >
                Start New Audit
              </button>
            </div>
          ) : (
            <>
              {/* Celebration banner when every open issue has been rectified & verified */}
              {activeScan.total_findings === 0 && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3">
                  <div className="flex items-center gap-2.5">
                    <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                    <div>
                      <p className="text-sm font-semibold text-emerald-500">
                        All Clear — 0 Open Errors Remaining in {activeScan.repo_name}
                      </p>
                      <p className="text-xs text-[var(--text-secondary)]">
                        {activeScan.resolved_findings} issue(s) rectified and verified across{" "}
                        {activeScan.total_files} file(s).
                      </p>
                    </div>
                  </div>
                  <a
                    href={api.downloadZipUrl(activeScan.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--btn-primary-bg)] px-3.5 py-1.5 text-xs font-semibold text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Export Verified Clean ZIP
                  </a>
                </div>
              )}

              {/* Top KPI metric cards */}
              <SummaryStats scan={activeScan} />

              {/* Two-column Workbench: Issues/Files sidebar (5 cols) + Studio/Chat (7 cols) */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                <div className="lg:col-span-5">
                  <FindingsPanel
                    findings={activeScan.findings}
                    files={activeScan.files}
                    selectedFindingId={selectedFinding?.id ?? null}
                    selectedFilePath={activeFile?.file_path ?? null}
                    categoryFilter={categoryFilter}
                    severityFilter={severityFilter}
                    statusFilter={statusFilter}
                    onCategoryChange={setCategoryFilter}
                    onSeverityChange={setSeverityFilter}
                    onStatusChange={setStatusFilter}
                    onSelectFinding={handleSelectFinding}
                    onSelectFile={handleSelectFile}
                  />
                </div>

                <div className="space-y-4 lg:col-span-7">
                  <PatchViewer
                    finding={selectedFinding}
                    activeFile={activeFile}
                    fileOpenFindings={fileOpenFindings}
                    fixing={fixing}
                    applying={applying}
                    rectifyingFile={rectifyingFile}
                    savingFile={savingFile}
                    rectifySummary={rectifySummary}
                    onGenerateFix={handleGenerateFix}
                    onApplyFix={handleApplyFix}
                    onRectifyFile={handleRectifyFile}
                    onSaveFile={handleSaveFile}
                  />
                  <CodebaseChat
                    messages={activeScan.chat_messages}
                    sending={chatSending}
                    onSend={handleSendChat}
                  />
                </div>
              </div>
            </>
          )}
        </main>
      )}

      {/* Multi-source ingestion modal */}
      <ScannerModal
        open={scannerOpen}
        scanning={scanning}
        onClose={() => setScannerOpen(false)}
        onScanRemote={handleRunRemoteScan}
        onScanUpload={handleRunUploadScan}
      />

      {/* Supabase Auth modal */}
      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={() => refreshScans()}
      />

      {/* Floating AuditBot assistant available across all views */}
      <AuditBotWidget
        activeScanId={activeScan?.id ?? null}
        activeRepoName={activeScan?.repo_name ?? null}
      />
    </div>
  );
}
