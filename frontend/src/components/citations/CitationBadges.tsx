import { BookOpen, ChevronDown, ChevronUp } from "lucide-react";
import { useState } from "react";
import { groupCitations } from "../../lib/citations";
import type { SourceRef } from "../../types/api";

interface CitationBadgesProps {
  sources: SourceRef[];
  grounded?: boolean;
}

export function CitationBadges({ sources, grounded = true }: CitationBadgesProps) {
  const [expandedKey, setExpandedKey] = useState<string | null>(null);

  if (!grounded || sources.length === 0) return null;

  const grouped = groupCitations(sources);
  const active = grouped.find((g) => g.key === expandedKey);

  return (
    <div className="space-y-3 border-t border-hairline pt-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono-meta inline-flex items-center gap-1.5 text-[10px] font-medium tracking-[0.16em] text-ink-subtle uppercase">
          <BookOpen className="h-3.5 w-3.5 text-jade" aria-hidden="true" />
          Citations
        </span>
        {grouped.map((group) => {
          const isOpen = expandedKey === group.key;
          const hasText = group.excerpts.length > 0;
          return (
            <button
              key={group.key}
              type="button"
              disabled={!hasText}
              onClick={() => setExpandedKey(isOpen ? null : group.key)}
              className={`font-mono-meta inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] transition ${
                isOpen
                  ? "border-obsidian bg-obsidian text-porcelain"
                  : "border-hairline-strong bg-porcelain text-ink hover:border-jade hover:text-jade"
              } ${!hasText ? "cursor-default opacity-75" : ""}`}
            >
              <span>
                p.{group.page}:{group.paragraph_id}
              </span>
              {hasText &&
                (isOpen ? (
                  <ChevronUp className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3 w-3" aria-hidden="true" />
                ))}
            </button>
          );
        })}
      </div>

      {active && active.excerpts.length > 0 && (
        <div className="animate-rise space-y-2 rounded-2xl bg-linen/70 p-4 text-xs leading-relaxed text-ink">
          <p className="font-mono-meta text-[10px] tracking-[0.16em] text-jade uppercase">
            Source Excerpt · Page {active.page}, {active.paragraph_id}
          </p>
          {active.excerpts.map((excerpt, idx) => (
            <blockquote
              key={idx}
              className="border-l border-jade/40 pl-3.5 text-ink-muted italic"
            >
              “{excerpt}”
            </blockquote>
          ))}
        </div>
      )}
    </div>
  );
}
