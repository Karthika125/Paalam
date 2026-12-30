import { ShieldAlert } from "lucide-react";

interface UngroundedNoticeProps {
  topic?: string;
}

export function UngroundedNotice({ topic }: UngroundedNoticeProps) {
  return (
    <div
      role="status"
      className="animate-rise rounded-[1.75rem] border border-ochre/25 bg-ochre-soft/80 p-6 sm:p-7"
    >
      <div className="flex items-start gap-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-porcelain text-ochre shadow-xs ring-1 ring-ochre/20">
          <ShieldAlert className="h-5 w-5" aria-hidden="true" />
        </span>
        <div className="space-y-1.5">
          <p className="font-mono-meta text-[10px] tracking-[0.16em] text-ochre uppercase">
            Ungrounded Query · No Citation Shown
          </p>
          <p className="font-display text-2xl text-ink">
            Not covered in the textbook text we found.
          </p>
          <p className="max-w-xl text-sm leading-relaxed text-ink-muted">
            {topic ? (
              <>
                No supporting passage for <span className="font-semibold text-ink">“{topic}”</span>{" "}
                appeared in this chapter. Paalam refuses to guess or fabricate references.
              </>
            ) : (
              "Upload the matching page or rephrase your question to stay grounded in the textbook."
            )}
          </p>
          <p className="font-ml text-xs text-ink-muted">
            ലഭ്യമായ പാഠഭാഗങ്ങളിൽ ഈ വിഷയത്തെക്കുറിച്ചുള്ള പിന്തുണ കണ്ടെത്താനായില്ല.
          </p>
        </div>
      </div>
    </div>
  );
}
