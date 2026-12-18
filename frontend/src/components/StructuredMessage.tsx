import type { ReactNode } from "react"; // Type for rendered React element arrays

interface StructuredMessageProps {
  content: string; // Raw markdown-formatted reply from AuditBot, RAG Q&A, or Groq root-cause analysis
}

/** Parse inline **bold** and `code` tokens inside a single text line. */
function renderInline(text: string): ReactNode[] {
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g); // Split around **bold** and `code` spans
  return tokens.map((tok, i) => {
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
      return (
        <strong key={i} className="font-semibold text-[var(--text-primary)]">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
      return (
        <code
          key={i}
          className="rounded border border-[var(--border)] bg-[var(--bg-code)] px-1 py-0.5 font-mono text-[11px] text-[var(--text-primary)]"
        >
          {tok.slice(1, -1)}
        </code>
      );
    }
    return <span key={i}>{tok}</span>;
  });
}

/** Render markdown headings, bullet lists, numbered steps, and code blocks into clean UI blocks. */
export function StructuredMessage({ content }: StructuredMessageProps) {
  const lines = content.replace(/\r\n/g, "\n").split("\n"); // Normalize Windows CRLF newlines
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++; // Skip blank separator lines
      continue;
    }

    // Parse fenced ```code``` blocks
    if (trimmed.startsWith("```")) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      i++; // Advance past closing ``` fence
      blocks.push(
        <pre
          key={`code-${i}`}
          className="my-1.5 overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--bg-code)] p-2.5 font-mono text-[11px] leading-relaxed text-[var(--text-primary)]"
        >
          {codeLines.join("\n")}
        </pre>
      );
      continue;
    }

    // Parse markdown headings (#, ##, ###)
    const headingMatch = trimmed.match(/^#{1,3}\s+(.+)$/);
    if (headingMatch) {
      blocks.push(
        <h4
          key={`h-${i}`}
          className="mt-2 first:mt-0 border-b border-[var(--border)] pb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-primary)]"
        >
          {renderInline(headingMatch[1])}
        </h4>
      );
      i++;
      continue;
    }

    // Group consecutive `-`, `*`, or `•` bullet lines into a <ul>
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i++;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="space-y-1.5 pl-1">
          {items.map((item, idx) => (
            <li key={idx} className="flex items-start gap-2 text-xs leading-relaxed">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--text-muted)]" />
              <span className="text-[var(--text-secondary)]">{renderInline(item)}</span>
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Group consecutive `1. `, `2. ` lines into an <ol> with numbered badges
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: { num: string; body: string }[] = [];
      while (i < lines.length) {
        const m = lines[i].trim().match(/^(\d+)\.\s+(.+)$/);
        if (!m) break;
        items.push({ num: m[1], body: m[2] });
        i++;
      }
      blocks.push(
        <ol key={`ol-${i}`} className="space-y-1.5 pl-0.5">
          {items.map((item, idx) => (
            <li key={idx} className="flex items-start gap-2 text-xs leading-relaxed">
              <span className="mt-0.5 shrink-0 rounded border border-[var(--border)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--text-primary)]">
                {item.num}
              </span>
              <span className="text-[var(--text-secondary)]">{renderInline(item.body)}</span>
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Fallback: render standard prose paragraph
    blocks.push(
      <p key={`p-${i}`} className="text-xs leading-relaxed text-[var(--text-secondary)]">
        {renderInline(trimmed)}
      </p>
    );
    i++;
  }

  return <div className="space-y-2">{blocks}</div>;
}
