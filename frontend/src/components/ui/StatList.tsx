import React from "react";

export interface Stat {
  label: string;
  value: React.ReactNode;
  /** One plain sentence on how to read the number. */
  note?: React.ReactNode;
  /** The technical name, kept as a secondary label for the report. */
  term?: string;
}

/** Measurements as a ruled list: what it is on the left, the number on the right. */
export const StatList: React.FC<{ stats: Stat[] }> = ({ stats }) => (
  <dl className="grid grid-cols-1 gap-px overflow-hidden rounded-xl border border-zinc-200 bg-zinc-200 md:grid-cols-2">
    {stats.map((s) => (
      <div key={s.label} className="flex items-start justify-between gap-4 bg-white px-4 py-3">
        <dt className="min-w-0">
          <span className="block text-sm font-medium text-zinc-900">{s.label}</span>
          {s.note && <span className="block text-xs text-zinc-600">{s.note}</span>}
          {s.term && <span className="block text-[11px] text-zinc-500">{s.term}</span>}
        </dt>
        <dd className="shrink-0 text-right font-display text-2xl font-semibold leading-none text-zinc-950 tabular-nums">{s.value}</dd>
      </div>
    ))}
  </dl>
);
