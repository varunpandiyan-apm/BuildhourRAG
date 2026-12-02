import { ArrowUpRight, Link2 } from "lucide-react";

import type { Citation } from "@/types";

export default function CitationLink({ citation }: { citation: Citation }) {
  return (
    <a
      href={citation.url}
      target="_blank"
      rel="noopener noreferrer"
      className="group mt-3 flex w-full items-center gap-3 rounded-xl border border-border bg-accent-soft px-3 py-2.5 text-left transition-colors hover:border-accent hover:bg-white focus-visible:border-accent"
    >
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white text-accent shadow-sm">
        <Link2 className="h-4 w-4" aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[11px] font-medium uppercase tracking-wide text-muted">
          Source
        </span>
        <span className="block truncate text-sm font-medium text-foreground">
          {citation.label || "Official Groww page"}
        </span>
      </span>
      <ArrowUpRight
        className="h-4 w-4 shrink-0 text-muted transition-colors group-hover:text-accent"
        aria-hidden="true"
      />
    </a>
  );
}
