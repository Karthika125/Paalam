interface LoadingCardProps {
  label?: string;
  lines?: number;
}

export function LoadingCard({ label = "Loading...", lines = 3 }: LoadingCardProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="surface-porcelain rounded-[2rem] p-7 sm:p-8"
    >
      <div className="mb-5 flex items-center gap-3">
        <span className="relative flex h-2.5 w-2.5" aria-hidden="true">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-jade opacity-60" />
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-jade" />
        </span>
        <span className="font-mono-meta text-[11px] tracking-[0.14em] text-ink-muted uppercase">
          {label}
        </span>
      </div>
      <div className="space-y-3">
        {Array.from({ length: lines }).map((_, idx) => (
          <div
            key={idx}
            className={`h-3 animate-pulse rounded-full bg-linen ${
              idx === lines - 1 ? "w-1/2" : idx % 2 === 1 ? "w-11/12" : "w-full"
            }`}
          />
        ))}
      </div>
    </div>
  );
}
