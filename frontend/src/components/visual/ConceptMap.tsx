import { ArrowRight } from "lucide-react";
import type { ConceptVisual } from "../../types/api";

interface ConceptMapProps {
  visual: ConceptVisual;
}

export function ConceptMap({ visual }: ConceptMapProps) {
  if (!visual.nodes.length) return null;

  const nodeById = new Map(visual.nodes.map((node) => [node.id, node]));

  return (
    <section className="surface-obsidian rounded-[2rem] p-6 text-porcelain sm:p-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-2 border-b border-white/10 pb-4">
        <div>
          <p className="font-mono-meta text-[10px] tracking-[0.2em] text-[#e5a86e] uppercase">
            Concept Architecture
          </p>
          <h4 className="font-display mt-1 text-2xl text-porcelain sm:text-3xl">
            {visual.title}
          </h4>
        </div>
        <span className="font-mono-meta text-[10px] tracking-wider text-porcelain/75 uppercase">
          {visual.nodes.length} nodes · {visual.edges.length} links
        </span>
      </div>

      {/* Sculptural numbered node grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {visual.nodes.map((node, idx) => (
          <div
            key={node.id}
            className="rounded-2xl border border-white/10 bg-white/[0.04] p-4 transition hover:border-[#7fd1bc]/40 hover:bg-white/[0.07]"
          >
            <span className="font-mono-meta text-[10px] text-porcelain/75">
              {String(idx + 1).padStart(2, "0")}
            </span>
            <p className="mt-1 text-sm font-semibold text-porcelain">{node.label_en}</p>
            {node.label_ml && (
              <p className="font-ml mt-0.5 text-xs text-[#7fd1bc]">{node.label_ml}</p>
            )}
          </div>
        ))}
      </div>

      {/* Edge ledger */}
      {visual.edges.length > 0 && (
        <div className="mt-6 space-y-2 border-t border-white/10 pt-5">
          <p className="font-mono-meta text-[10px] tracking-[0.18em] text-porcelain/75 uppercase">
            Relationships
          </p>
          <div className="divide-y divide-white/[0.06]">
            {visual.edges.map((edge, idx) => {
              const source = nodeById.get(edge.source);
              const target = nodeById.get(edge.target);
              if (!source || !target) return null;
              return (
                <div
                  key={`${edge.source}-${edge.target}-${idx}`}
                  className="flex flex-wrap items-center gap-2.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-porcelain/90">{source.label_en}</span>
                  <span className="font-mono-meta inline-flex items-center gap-1 rounded-full bg-white/[0.08] px-2.5 py-0.5 text-[10px] text-[#e5a86e]">
                    {edge.label || "links to"}
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </span>
                  <span className="font-semibold text-[#7fd1bc]">{target.label_en}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
