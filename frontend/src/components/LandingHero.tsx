import { useState } from "react"; // Tracks active interactive language tab on the intro console
import {
  ArrowRight,
  CheckCircle2,
  FileWarning,
  Layers,
  Play,
  ShieldCheck,
} from "lucide-react"; // Icons for hero actions and inspector console

interface LandingHeroProps {
  hasSavedScans: boolean; // Shows "Workbench" shortcut button if scans exist
  scanning: boolean; // True while Root Mind demo scan is running
  onGetStarted: () => void; // Opens multi-source New Audit modal
  onRunDemo: () => void; // Immediately runs sample Root Mind Exemplar scan
  onOpenWorkbench: () => void; // Switches directly into the Audit Workbench
}

// Interactive before/after audit examples displayed in the landing inspector
const SAMPLE_TABS = [
  {
    id: "cpp-mem",
    label: "audio_buffer.cpp",
    lang: "C++17 · Tree-sitter AST",
    rule: "MEM002 · CRITICAL",
    issue: "Heap allocation `scratch` leaked on early `return -1;` at line 13",
    before: `float* scratch = new float[1024];\nif (input == nullptr || size <= 0) {\n    return -1; // leaks scratch\n}\ndelete[] scratch;`,
    after: `auto scratch = std::make_unique<float[]>(1024);\nif (input == nullptr || size <= 0) {\n    return -1; // RAII auto-freed\n}`,
    metric: "1 leak -> 0 issues",
  },
  {
    id: "cpp-race",
    label: "worker_pool.cpp",
    lang: "C++17 · Concurrency Rule",
    rule: "RACE001 · HIGH",
    issue: "Thread lambda mutates `task_queue_` & `processed_count_` without mutex",
    before: `workers.emplace_back([this]() {\n    while (!task_queue_.empty()) {\n        int task = task_queue_.front();\n        task_queue_.pop();\n        processed_count_++;\n    }\n});`,
    after: `workers.emplace_back([this]() {\n    std::lock_guard<std::mutex> lock(queue_mtx_);\n    while (!task_queue_.empty()) {\n        int task = task_queue_.front();\n        task_queue_.pop();\n        processed_count_++;\n    }\n});`,
    metric: "1 race -> 0 issues",
  },
  {
    id: "java-sec",
    label: "UserOrderService.java",
    lang: "Java · Polyglot Rules + AI",
    rule: "SEC001 / SEC003 · CRITICAL",
    issue: "Hardcoded API secret + SQL concatenation + unclosed BufferedReader",
    before: `String API_KEY = "sk-live9876...";\nString sql = "SELECT * FROM users WHERE username = " + username;\nif (role == "admin") { ... }`,
    after: `String apiKey = System.getenv("ORDER_API_KEY");\nPreparedStatement ps = conn.prepareStatement(\n    "SELECT * FROM users WHERE username = ?");\nps.setString(1, username);\nif ("admin".equals(role)) { ... }`,
    metric: "6 mistakes -> 0 issues",
  },
  {
    id: "py-ast",
    label: "pipeline_loader.py",
    lang: "Python · Native AST",
    rule: "PY001 / PY002 · MEDIUM",
    issue: "Mutable default list `items=[]`, bare `except:`, and `== None`",
    before: `def load_batch(items=[]):\n    items.append("default_frame")\n    return items\nif fallback_cfg == None: ...`,
    after: `def load_batch(items=None):\n    batch = [] if items is None else list(items)\n    batch.append("default_frame")\n    return batch\nif fallback_cfg is None: ...`,
    metric: "4 issues -> 0 issues",
  },
];

// Technical rule coverage matrix displayed below the interactive inspector
const ENGINE_MATRIX = [
  {
    language: "C / C++",
    parser: "tree-sitter-cpp AST",
    rules: "MEM001/002 leaks, RACE001 threads, CPP001–003",
    rectify: "RAII smart pointers, mutex guards, AST re-verify",
  },
  {
    language: "Python",
    parser: "Native ast.parse()",
    rules: "RACE002 threading, PY001–004 anti-patterns, SYN001",
    rectify: "Safe defaults, typed exceptions, identity checks",
  },
  {
    language: "Java / JS / TS / Go / SQL / JSON",
    parser: "Polyglot Static + AI Engine",
    rules: "SEC001–003 secrets/XSS/SQLi, JSON001, JS001–003, GEN001–002",
    rectify: "Full-file minor & major cleanup + clean ZIP export",
  },
];

/** DevSecOps-style landing console explaining CodeAudit AI with an interactive diff preview. */
export function LandingHero({
  hasSavedScans,
  scanning,
  onGetStarted,
  onRunDemo,
  onOpenWorkbench,
}: LandingHeroProps) {
  const [activeTabId, setActiveTabId] = useState("cpp-mem"); // Selected sample file tab
  const activeDemo = SAMPLE_TABS.find((t) => t.id === activeTabId) ?? SAMPLE_TABS[0];

  return (
    <div className="bg-editorial-grid min-h-[calc(100vh-57px)]">
      <section className="mx-auto max-w-[1360px] px-5 pb-14 pt-8 lg:pt-10">
        {/* Top Command Header */}
        <div className="flex flex-col justify-between gap-6 border-b border-[var(--border)] pb-8 lg:flex-row lg:items-end">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-md border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-1 font-mono text-[11px] font-medium text-[var(--accent)]">
              <ShieldCheck className="h-3.5 w-3.5" />
              STATIC AST AUDITOR · SEMANTIC VECTOR RAG · AUTOMATED RECTIFICATION
            </div>

            <h1 className="mt-4 text-3xl font-bold tracking-tight text-[var(--text-primary)] sm:text-4xl lg:text-[42px] lg:leading-[1.12]">
              Detect Structural Bugs, Rectify Every Mistake, Verify Zero Errors.
            </h1>

            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[var(--text-secondary)] sm:text-base">
              Upload any file, paste code, or connect a GitHub repository. CodeAudit inspects syntax
              trees for memory leaks, race conditions, security flaws, and minor anti-patterns—then
              generates verified patches and exports clean source code.
            </p>
          </div>

          {/* Primary intro CTA buttons */}
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={onGetStarted}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--btn-primary-bg)] px-5 py-2.5 text-sm font-semibold text-[var(--btn-primary-text)] transition hover:bg-[var(--btn-primary-hover)]"
            >
              Get Started
              <ArrowRight className="h-4 w-4" />
            </button>

            <button
              type="button"
              disabled={scanning}
              onClick={onRunDemo}
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 py-2.5 text-sm font-medium text-[var(--text-primary)] transition hover:border-[var(--accent-border)] disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5 text-[var(--accent)]" />
              {scanning ? "Scanning..." : "Run Root Mind Demo"}
            </button>

            {hasSavedScans && (
              <button
                type="button"
                onClick={onOpenWorkbench}
                className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] px-4 py-2.5 text-sm font-medium text-[var(--text-secondary)] transition hover:text-[var(--text-primary)]"
              >
                <Layers className="h-4 w-4" />
                Workbench
              </button>
            )}
          </div>
        </div>

        {/* Interactive Multi-Language Before vs. Rectified Inspector Console */}
        <div className="mt-8 overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-2xl">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--bg-elevated)] px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-1.5">
              {SAMPLE_TABS.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTabId(tab.id)}
                  className={`rounded-md px-3 py-1 font-mono text-xs transition ${
                    tab.id === activeTabId
                      ? "border border-[var(--accent-border)] bg-[var(--accent-soft)] font-semibold text-[var(--accent)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-3 font-mono text-[11px]">
              <span className="text-[var(--text-muted)]">{activeDemo.lang}</span>
              <span className="inline-flex items-center gap-1 rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 font-semibold text-emerald-500">
                <CheckCircle2 className="h-3 w-3" />
                {activeDemo.metric}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 divide-y divide-[var(--border)] lg:grid-cols-2 lg:divide-x lg:divide-y-0">
            {/* Before / Flagged Pane */}
            <div className="bg-[var(--bg-code)] p-4">
              <div className="mb-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold text-rose-500">
                  <FileWarning className="h-3.5 w-3.5" />
                  DETECTED: {activeDemo.rule}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">Before Fix</span>
              </div>
              <p className="mb-3 rounded-md border border-rose-500/25 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-400">
                {activeDemo.issue}
              </p>
              <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-[var(--text-secondary)]">
                {activeDemo.before}
              </pre>
            </div>

            {/* After / Rectified & Verified Pane */}
            <div className="bg-[var(--bg-code)] p-4">
              <div className="mb-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold text-emerald-500">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  RECTIFIED &amp; AST VERIFIED
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">
                  Ready to Save / Export ZIP
                </span>
              </div>
              <p className="mb-3 rounded-md border border-emerald-500/25 bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-500">
                Re-audited after patch: 0 errors remaining in {activeDemo.label}
              </p>
              <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-[var(--text-primary)]">
                {activeDemo.after}
              </pre>
            </div>
          </div>
        </div>

        {/* Rule Engine Coverage Matrix Table */}
        <div className="mt-8 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
          <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--bg-elevated)] px-4 py-2.5">
            <span className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
              Supported Parsers &amp; Rectification Matrix
            </span>
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              All text &amp; source extensions accepted
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--bg-app)] font-mono text-[11px] text-[var(--text-muted)]">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Language / Format</th>
                  <th className="px-4 py-2.5 font-medium">Engine</th>
                  <th className="px-4 py-2.5 font-medium">Checks Detected</th>
                  <th className="px-4 py-2.5 font-medium">Rectification Output</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {ENGINE_MATRIX.map((row) => (
                  <tr key={row.language} className="hover:bg-[var(--bg-elevated)]/40">
                    <td className="px-4 py-3 font-mono font-semibold text-[var(--text-primary)]">
                      {row.language}
                    </td>
                    <td className="px-4 py-3 font-mono text-[var(--accent)]">{row.parser}</td>
                    <td className="px-4 py-3 text-[var(--text-secondary)]">{row.rules}</td>
                    <td className="px-4 py-3 text-[var(--text-secondary)]">{row.rectify}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}
