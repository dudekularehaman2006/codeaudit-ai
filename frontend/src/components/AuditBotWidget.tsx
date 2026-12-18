import { useState, type FormEvent } from "react"; // Drawer state & form typing
import { Bot, Loader2, MessageSquare, Send, X } from "lucide-react"; // Assistant UI icons
import { api } from "../api/client"; // Calls POST /api/assistant
import type { AssistantMessage } from "../types"; // Assistant message structure
import { StructuredMessage } from "./StructuredMessage"; // Renders structured headings/bullets

interface AuditBotWidgetProps {
  activeScanId: string | null; // Optional open scan UUID for repo-aware answers
  activeRepoName: string | null; // Display name of active scan
}

// Starter prompts displayed when conversation begins
const HELP_PROMPTS = [
  "How do I upload & rectify a file?",
  "What bugs does CodeAudit detect?",
  "Explain memory leaks vs race conditions",
];

/** Floating bottom-right AI assistant providing platform guidance and code debugging help. */
export function AuditBotWidget({ activeScanId, activeRepoName }: AuditBotWidgetProps) {
  const [open, setOpen] = useState(false); // Drawer expanded/collapsed toggle
  const [input, setInput] = useState(""); // Current user input
  const [loading, setLoading] = useState(false); // True while waiting on Groq reply
  const [messages, setMessages] = useState<AssistantMessage[]>([
    {
      role: "assistant",
      content:
        "### AuditBot Ready\n- **Platform Help:** Ask what CodeAudit AI does, supported languages, or how to export clean ZIPs.\n- **Code Debugging:** Ask about memory leaks, race conditions, or issues in your active files.",
    },
  ]);

  const sendPrompt = async (text: string) => {
    if (!text.trim() || loading) return;
    const userMsg: AssistantMessage = { role: "user", content: text.trim() };
    const nextHistory = [...messages, userMsg];
    setMessages(nextHistory);
    setInput("");
    setLoading(true);

    try {
      const res = await api.askAssistant(text.trim(), activeScanId, nextHistory);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: res.reply, citations: res.citations },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: err instanceof Error ? `Error: ${err.message}` : "Unable to reach AuditBot.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendPrompt(input);
  };

  return (
    <div className="fixed bottom-5 right-5 z-40">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="flex items-center gap-2 rounded-full border border-[var(--border-strong)] bg-[var(--btn-primary-bg)] px-4 py-2.5 text-xs font-semibold text-[var(--btn-primary-text)] shadow-xl transition hover:bg-[var(--btn-primary-hover)]"
        >
          <Bot className="h-4 w-4" />
          <span>Assistant</span>
        </button>
      ) : (
        <div className="flex h-[480px] w-[360px] max-w-[92vw] flex-col overflow-hidden rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-2xl">
          {/* Assistant header */}
          <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--bg-elevated)] px-4 py-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)]">
                <Bot className="h-4 w-4" />
              </div>
              <div>
                <p className="text-xs font-semibold text-[var(--text-primary)]">AuditBot</p>
                <p className="font-mono text-[10px] text-[var(--text-muted)]">
                  {activeRepoName ? `Context: ${activeRepoName}` : "Platform & Debug Help"}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-lg p-1 text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Scrollable assistant messages */}
          <div className="flex-1 space-y-2.5 overflow-y-auto p-3.5">
            {messages.map((msg, idx) => (
              <div
                key={idx}
                className={`rounded-lg border p-2.5 text-xs leading-relaxed ${
                  msg.role === "user"
                    ? "ml-8 border-[var(--border-strong)] bg-[var(--bg-elevated)] text-[var(--text-primary)]"
                    : "mr-4 border-[var(--border)] bg-[var(--bg-app)] text-[var(--text-primary)]"
                }`}
              >
                <StructuredMessage content={msg.content} />
                {msg.citations && msg.citations.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {msg.citations.slice(0, 3).map((c, i) => (
                      <span
                        key={`${c.file_path}-${i}`}
                        className="rounded border border-[var(--border)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]"
                      >
                        {c.file_path}:{c.start_line}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {/* Quick help buttons before first user turn */}
            {messages.length <= 1 && (
              <div className="space-y-1.5 pt-1">
                <p className="flex items-center gap-1 font-mono text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  <MessageSquare className="h-3 w-3" /> Quick Help
                </p>
                {HELP_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendPrompt(q)}
                    className="block w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-2.5 py-1.5 text-left text-[11px] text-[var(--text-secondary)] transition hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Input bar */}
          <form
            onSubmit={handleSubmit}
            className="flex gap-2 border-t border-[var(--border)] bg-[var(--bg-elevated)] p-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask AuditBot anything..."
              className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--border-strong)] focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="flex items-center justify-center rounded-lg bg-[var(--btn-primary-bg)] px-3 py-1.5 text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
