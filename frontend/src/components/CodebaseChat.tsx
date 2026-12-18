import { useState, type FormEvent } from "react"; // Input state & form submit type
import { Loader2, Send } from "lucide-react"; // Icons for send button
import type { ChatMessage } from "../types"; // Persisted RAG chat message interface
import { StructuredMessage } from "./StructuredMessage"; // Markdown bullet & heading renderer

interface CodebaseChatProps {
  messages: ChatMessage[]; // Chronological Q&A messages for active scan
  sending: boolean; // True while waiting on FAISS + Groq response
  onSend: (question: string) => void; // Submits question to POST /api/scans/{id}/chat
}

// One-click starter queries shown before the user sends their first question
const STARTER_QUESTIONS = [
  "Where is heap memory leaked in the audio processor?",
  "How do worker threads handle shared state?",
  "What minor or major anti-patterns remain?",
];

/** Natural-language codebase Q&A panel backed by FAISS retrieval and Groq. */
export function CodebaseChat({ messages, sending, onSend }: CodebaseChatProps) {
  const [input, setInput] = useState(""); // Controlled chat input string

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || sending) return;
    onSend(input.trim());
    setInput(""); // Clear input box immediately after dispatching
  };

  return (
    <div className="flex h-[325px] flex-col rounded-xl border border-[var(--border)] bg-[var(--bg-surface)]">
      {/* Panel header */}
      <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-2.5">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
          Codebase Semantic Q&amp;A
        </h2>
        <span className="font-mono text-[10px] text-[var(--text-muted)]">FAISS + Groq RAG</span>
      </div>

      {/* Scrollable conversation area */}
      <div className="flex-1 space-y-3 overflow-y-auto p-3.5">
        {messages.length === 0 ? (
          <div className="space-y-2">
            <p className="text-xs text-[var(--text-secondary)]">
              Query functions, memory ownership, concurrency, or architecture across the audited
              files:
            </p>
            <div className="flex flex-wrap gap-1.5">
              {STARTER_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => onSend(q)}
                  className="rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-2.5 py-1 text-left text-xs text-[var(--text-secondary)] transition hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`rounded-lg border p-3 text-xs leading-relaxed ${
                msg.role === "user"
                  ? "ml-10 border-[var(--border-strong)] bg-[var(--bg-elevated)] text-[var(--text-primary)]"
                  : "mr-6 border-[var(--border)] bg-[var(--bg-app)] text-[var(--text-primary)]"
              }`}
            >
              <p className="mb-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                {msg.role === "user" ? "Developer" : "CodeAudit"}
              </p>
              <StructuredMessage content={msg.content} />
              {/* Render file:line citation badges retrieved by FAISS */}
              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {msg.citations.map((cit, idx) => (
                    <span
                      key={`${cit.file_path}-${idx}`}
                      className="rounded border border-[var(--border)] bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]"
                    >
                      {cit.file_path}:{cit.start_line}-{cit.end_line} ({cit.symbol_name})
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {/* Chat input bar */}
      <form onSubmit={handleSubmit} className="flex gap-2 border-t border-[var(--border)] p-2.5">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about any symbol, file, or bug in this workspace..."
          className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--border-strong)] focus:outline-none"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="flex items-center gap-1.5 rounded-lg bg-[var(--btn-primary-bg)] px-3 py-1.5 text-xs font-semibold text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
        >
          {sending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
          Ask
        </button>
      </form>
    </div>
  );
}
