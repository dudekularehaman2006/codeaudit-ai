import {
  Download,
  Flame,
  HardDriveUpload,
  Loader2,
  LogIn,
  LogOut,
  Plus,
  ShieldCheck,
  Sun,
  Terminal,
} from "lucide-react"; // Navigation & theme icons
import type { ScanSummary } from "../types"; // Scan summary type for history dropdown

export type AppTheme = "emerald" | "ivory" | "copper"; // Supported UI color themes

interface TopBarProps {
  view: "landing" | "workbench"; // Active page view
  theme: AppTheme; // Active CSS theme
  scans: ScanSummary[]; // Saved scan history list
  activeScan: ScanSummary | null; // Currently selected scan
  scanning: boolean; // True while sample/remote scan is running
  savingDisk: boolean; // True while writing local repo edits to disk
  userEmail: string | null; // Authenticated Supabase email or null
  supabaseEnabled: boolean; // True if Supabase keys are set
  groqConfigured: boolean | null; // Backend Groq key status from /health
  downloadUrl: string | null; // ZIP download URL for active scan
  onChangeTheme: (theme: AppTheme) => void;
  onSetView: (view: "landing" | "workbench") => void;
  onOpenScanner: () => void;
  onRunDemo: () => void;
  onSelectScan: (scanId: string) => void;
  onSaveToDisk: () => void;
  onOpenAuth: () => void;
  onSignOut: () => void;
}

/** Sticky top navigation bar with view tabs, theme switcher, audit triggers, export, and auth. */
export function TopBar({
  view,
  theme,
  scans,
  activeScan,
  scanning,
  savingDisk,
  userEmail,
  supabaseEnabled,
  groqConfigured,
  downloadUrl,
  onChangeTheme,
  onSetView,
  onOpenScanner,
  onRunDemo,
  onSelectScan,
  onSaveToDisk,
  onOpenAuth,
  onSignOut,
}: TopBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--bg-surface)]/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1460px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        {/* Left: Brand logo & Console/Workbench switcher */}
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => onSetView("landing")}
            className="flex items-center gap-2.5 text-left transition hover:opacity-85"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold tracking-tight text-[var(--text-primary)]">
                  CodeAudit<span className="text-[var(--accent)]">.ai</span>
                </span>
                <span className="hidden items-center gap-1 rounded border border-[var(--border)] bg-[var(--bg-app)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)] sm:inline-flex">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  AST ENGINE
                </span>
              </div>
            </div>
          </button>

          <nav className="hidden items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg-app)] p-0.5 text-xs md:flex">
            <button
              type="button"
              onClick={() => onSetView("landing")}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                view === "landing"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Console Intro
            </button>
            <button
              type="button"
              onClick={() => onSetView("workbench")}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                view === "workbench"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Audit Workbench
            </button>
          </nav>
        </div>

        {/* Right: Theme switcher, scan actions, history, ZIP/disk export, auth */}
        <div className="flex flex-wrap items-center gap-2">
          {groqConfigured === false && (
            <span className="rounded-md border border-amber-500/35 bg-amber-500/10 px-2 py-1 font-mono text-[10px] text-amber-500">
              AST-Only Mode
            </span>
          )}

          {/* 3-theme selector persisted in localStorage */}
          <div
            className="flex items-center rounded-lg border border-[var(--border)] bg-[var(--bg-app)] p-0.5 text-[11px]"
            title="Switch console theme"
          >
            <button
              type="button"
              onClick={() => onChangeTheme("emerald")}
              className={`flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                theme === "emerald"
                  ? "bg-[var(--bg-elevated)] text-emerald-400"
                  : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              }`}
              title="Carbon Emerald"
            >
              <Terminal className="h-3 w-3" />
              <span className="hidden lg:inline">Emerald</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeTheme("ivory")}
              className={`flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                theme === "ivory"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)]"
                  : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              }`}
              title="Swiss Ivory Light"
            >
              <Sun className="h-3 w-3" />
              <span className="hidden lg:inline">Ivory</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeTheme("copper")}
              className={`flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                theme === "copper"
                  ? "bg-[var(--bg-elevated)] text-orange-400"
                  : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              }`}
              title="Compiler Copper"
            >
              <Flame className="h-3 w-3" />
              <span className="hidden lg:inline">Copper</span>
            </button>
          </div>

          <button
            type="button"
            onClick={onOpenScanner}
            className="flex items-center gap-1.5 rounded-lg bg-[var(--btn-primary-bg)] px-3 py-1.5 text-xs font-semibold text-[var(--btn-primary-text)] transition hover:bg-[var(--btn-primary-hover)]"
          >
            <Plus className="h-3.5 w-3.5" />
            New Audit
          </button>

          <button
            type="button"
            disabled={scanning}
            onClick={onRunDemo}
            className="flex items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:border-[var(--accent-border)] disabled:opacity-50"
          >
            {scanning && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Run Sample
          </button>

          {scans.length > 0 && (
            <select
              value={activeScan?.id ?? ""}
              onChange={(e) => onSelectScan(e.target.value)}
              aria-label="Select audit history"
              className="max-w-[180px] rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] focus:border-[var(--accent-border)] focus:outline-none"
            >
              {scans.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.repo_name} ({s.total_findings} open)
                </option>
              ))}
            </select>
          )}

          {activeScan && downloadUrl && (
            <a
              href={downloadUrl}
              className="flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-primary)] transition hover:border-[var(--accent-border)]"
            >
              <Download className="h-3.5 w-3.5 text-[var(--accent)]" />
              Export ZIP
            </a>
          )}

          {activeScan?.source_type === "local" && (
            <button
              type="button"
              disabled={savingDisk}
              onClick={onSaveToDisk}
              className="flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-xs font-medium text-amber-500 transition hover:bg-amber-500/20 disabled:opacity-50"
            >
              {savingDisk ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <HardDriveUpload className="h-3.5 w-3.5" />
              )}
              Save to Disk
            </button>
          )}

          {userEmail ? (
            <button
              type="button"
              onClick={onSignOut}
              className="flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              title={userEmail}
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="max-w-[95px] truncate">{userEmail}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onOpenAuth}
              className="flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <LogIn className="h-3.5 w-3.5 text-[var(--accent)]" />
              {supabaseEnabled ? "Sign In" : "Demo"}
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
