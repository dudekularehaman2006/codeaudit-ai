import { AlertTriangle, CheckCircle2, Cpu, FileCode2, Flame } from "lucide-react"; // KPI icons
import type { ScanDetail } from "../types"; // Active scan data model

interface SummaryStatsProps {
  scan: ScanDetail; // Current scan loaded in the Workbench
}

/** Displays top-level audit KPI counters (Files, Open Issues, Rectified, Memory/Race, Critical/High). */
export function SummaryStats({ scan }: SummaryStatsProps) {
  // Filter to unresolved findings to calculate live Critical/High risk count
  const openFindings = scan.findings.filter((f) => !f.is_resolved);
  const criticalHighCount = openFindings.filter(
    (f) => f.severity === "CRITICAL" || f.severity === "HIGH"
  ).length;

  // Define the 5 KPI card descriptors
  const cards = [
    {
      label: "Files Audited",
      value: scan.total_files,
      icon: FileCode2,
      iconColor: "text-[var(--text-secondary)]",
    },
    {
      label: "Open Issues",
      value: scan.total_findings,
      icon: Flame,
      iconColor: scan.total_findings === 0 ? "text-emerald-500" : "text-rose-500",
    },
    {
      label: "Rectified",
      value: scan.resolved_findings,
      icon: CheckCircle2,
      iconColor: "text-emerald-500",
    },
    {
      label: "Memory & Race",
      value: scan.memory_leaks + scan.race_conditions,
      icon: Cpu,
      iconColor: "text-amber-500",
    },
    {
      label: "Critical / High",
      value: criticalHighCount,
      icon: AlertTriangle,
      iconColor: criticalHighCount === 0 ? "text-emerald-500" : "text-rose-500",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] px-4 py-3"
          >
            <div>
              <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                {card.label}
              </p>
              <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
                {card.value}
              </p>
            </div>
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)]">
              <Icon className={`h-4 w-4 ${card.iconColor}`} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
