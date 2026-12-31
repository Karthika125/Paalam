import {
  ArrowUpRight,
  Camera,
  ChevronDown,
  ChevronUp,
  FileText,
  Loader2,
  RotateCcw,
  Sparkles,
  Upload,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  buildLearningRequestFromRetrieve,
  explainTopic,
  getTextbookChapter,
  processTextbookChapter,
  retrieveTextbookPassages,
  uploadTextbookPage,
} from "../api";
import { CitationBadges } from "../components/citations/CitationBadges";
import { UngroundedNotice } from "../components/citations/UngroundedNotice";
import { AudioPlayer } from "../components/speech/AudioPlayer";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import type { LearningProfile, SavedChapterEntry } from "../lib/db";
import type { ExplainResponse } from "../types/api";

type ScanStep = "idle" | "uploading" | "ocr" | "retrieving" | "translating" | "done";

const STEP_LABELS: Record<Exclude<ScanStep, "idle" | "done">, string> = {
  uploading: "Uploading page…",
  ocr: "Reading text…",
  retrieving: "Finding key passages…",
  translating: "Translating to Malayalam…",
};

const STEP_ORDER: Array<Exclude<ScanStep, "idle" | "done">> = [
  "uploading",
  "ocr",
  "retrieving",
  "translating",
];

interface ScanPageProps {
  profile: LearningProfile;
  onSaveChapter: (entry: SavedChapterEntry) => Promise<void>;
  onOpenStudy: (chapterId: string) => void;
  onOpenLibrary: () => void;
}

export function ScanPage({
  profile,
  onSaveChapter,
  onOpenStudy,
}: ScanPageProps) {
  const cameraInputRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [topicFocus, setTopicFocus] = useState("");
  const [showOptions, setShowOptions] = useState(false);
  const [chapterTitle, setChapterTitle] = useState("");
  const [pageNumber, setPageNumber] = useState("");

  const [step, setStep] = useState<ScanStep>("idle");
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<ExplainResponse | null>(null);
  const [resultChapterId, setResultChapterId] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleSelectFile = (selected: File | null) => {
    setError(null);
    setResult(null);
    setStep("idle");
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }
    setFile(selected);
    if (selected && selected.type.startsWith("image/")) {
      setPreviewUrl(URL.createObjectURL(selected));
    }
  };

  const handleReset = () => {
    handleSelectFile(null);
    setTopicFocus("");
    setResultChapterId(null);
  };

  const handleScanAndTranslate = async () => {
    if (!file) {
      setError("Take a photo or choose a textbook page first.");
      return;
    }

    const parsedPage = pageNumber.trim() ? Number(pageNumber.trim()) : undefined;
    if (parsedPage !== undefined && (!Number.isInteger(parsedPage) || parsedPage < 1)) {
      setError("Page number must be a positive whole number.");
      return;
    }

    setError(null);
    setResult(null);

    try {
      setStep("uploading");
      const uploaded = await uploadTextbookPage({
        file,
        chapter_title: chapterTitle.trim() || undefined,
        page: parsedPage,
      });

      await onSaveChapter({
        chapter_id: uploaded.chapter_id,
        title: uploaded.title,
        status: uploaded.status,
        total_pages: uploaded.total_pages,
        updated_at: new Date().toISOString(),
      });

      setStep("ocr");
      const processed = await processTextbookChapter(uploaded.chapter_id);
      await onSaveChapter({
        chapter_id: processed.chapter_id,
        title: uploaded.title,
        status: processed.status,
        total_pages: uploaded.total_pages,
        updated_at: new Date().toISOString(),
      });

      let effectiveQuery = topicFocus.trim() || chapterTitle.trim();
      if (!effectiveQuery) {
        try {
          const info = await getTextbookChapter(processed.chapter_id);
          const heading = info.paragraphs.find((p) => p.block_type === "heading")?.text;
          const firstPara = info.paragraphs[0]?.text;
          effectiveQuery = (heading || firstPara || "Explain this textbook page").slice(0, 140);
        } catch {
          effectiveQuery = "Explain this textbook page";
        }
      }

      setStep("retrieving");
      const retrieved = await retrieveTextbookPassages({
        chapter_id: processed.chapter_id,
        query: effectiveQuery,
        top_k: 4,
      });

      setStep("translating");
      // Only a typed topic focus is the student's own question; otherwise the
      // section heading from retrieve is the right topic for the whole page.
      const learningReq = buildLearningRequestFromRetrieve(
        retrieved,
        {
          learning_level: profile.learning_level,
          language_balance: profile.language_balance,
        },
        topicFocus,
      );
      const explanation = await explainTopic(learningReq);

      setResultChapterId(processed.chapter_id);
      setResult(explanation);
      setStep("done");
    } catch (err) {
      setError(err);
      setStep("idle");
    }
  };

  const isWorking = step !== "idle" && step !== "done";
  const progressPct = isWorking
    ? ((STEP_ORDER.indexOf(step) + 1) / STEP_ORDER.length) * 100
    : step === "done"
      ? 100
      : 0;

  return (
    <div className="mx-auto max-w-2xl space-y-8 pt-2 sm:pt-6">
      {/* Ultra-clean centered header */}
      <div className="animate-rise text-center">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-ink sm:text-[2.6rem]">
          Scan a page. Understand it <span className="text-jade">clearly</span>.
        </h1>
      </div>

      {/* Minimalist Obsidian Scanner Instrument */}
      <section className="surface-obsidian animate-rise-delay-1 relative overflow-hidden rounded-[2rem] p-6 text-porcelain sm:p-10">
        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="sr-only"
          onChange={(e) => {
            handleSelectFile(e.target.files?.[0] ?? null);
            // Clear so picking the same file again (after Reset or a failed scan) still fires.
            e.target.value = "";
          }}
        />
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*,application/pdf"
          className="sr-only"
          onChange={(e) => {
            handleSelectFile(e.target.files?.[0] ?? null);
            e.target.value = "";
          }}
        />

        {!file ? (
          <div className="relative flex flex-col items-center justify-center py-10 text-center sm:py-14">
            {/* Minimal corner frame marks */}
            <span className="pointer-events-none absolute top-0 left-0 h-5 w-5 rounded-tl-sm border-t border-l border-[#7fd1bc]/75" />
            <span className="pointer-events-none absolute top-0 right-0 h-5 w-5 rounded-tr-sm border-t border-r border-[#7fd1bc]/75" />
            <span className="pointer-events-none absolute bottom-0 left-0 h-5 w-5 rounded-bl-sm border-b border-l border-[#7fd1bc]/75" />
            <span className="pointer-events-none absolute right-0 bottom-0 h-5 w-5 rounded-br-sm border-r border-b border-[#7fd1bc]/75" />

            <button
              type="button"
              onClick={() => cameraInputRef.current?.click()}
              className="group flex h-20 w-20 items-center justify-center rounded-full bg-porcelain text-obsidian shadow-[0_12px_40px_-8px_rgba(127,209,188,0.45)] transition duration-200 hover:scale-105 hover:bg-[#7fd1bc]"
              aria-label="Take a photo of a textbook page"
            >
              <Camera className="h-8 w-8" strokeWidth={1.75} aria-hidden="true" />
            </button>

            <p className="mt-7 text-sm font-medium text-porcelain/90">
              Take a photo of any English science page
            </p>

            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-porcelain/75 underline decoration-white/25 underline-offset-4 transition hover:text-porcelain hover:decoration-white/70"
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              or upload an image / PDF
            </button>
          </div>
        ) : (
          <div className="space-y-6">
            <div className="relative overflow-hidden rounded-2xl bg-black/30">
              {previewUrl ? (
                <img
                  src={previewUrl}
                  alt="Selected textbook page preview"
                  className="mx-auto max-h-72 w-full object-contain sm:max-h-80"
                />
              ) : (
                <div className="flex flex-col items-center justify-center gap-2 py-14 text-center">
                  <FileText className="h-9 w-9 text-[#7fd1bc]" strokeWidth={1.6} aria-hidden="true" />
                  <p className="text-sm font-medium text-porcelain">{file.name}</p>
                  <p className="font-mono-meta text-xs text-porcelain/75">
                    {(file.size / 1024).toFixed(0)} KB
                  </p>
                </div>
              )}

              {!isWorking && (
                <button
                  type="button"
                  onClick={handleReset}
                  className="inline-flex items-center gap-1.5 rounded-full bg-obsidian/90 px-3.5 py-1.5 text-xs font-medium text-porcelain ring-1 ring-white/20 transition hover:bg-obsidian"
                  style={{ position: "absolute", top: 12, right: 12 }}
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  Retake
                </button>
              )}
            </div>

            <div className="flex flex-col gap-3 sm:flex-row">
              <input
                type="text"
                value={topicFocus}
                disabled={isWorking}
                onChange={(e) => setTopicFocus(e.target.value)}
                placeholder="Topic focus (optional)"
                className="font-ml min-w-0 flex-1 rounded-full border border-white/15 bg-white/[0.07] px-5 py-3 text-sm text-porcelain placeholder:text-porcelain/60 focus:border-[#7fd1bc] focus:outline-none disabled:opacity-60"
              />
              <button
                type="button"
                onClick={handleScanAndTranslate}
                disabled={isWorking}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-porcelain px-7 py-3 text-sm font-semibold text-obsidian transition hover:bg-[#7fd1bc] disabled:opacity-70"
              >
                {isWorking ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                )}
                <span>{isWorking ? "Translating…" : "Translate"}</span>
              </button>
            </div>

            {/* Quiet expandable metadata */}
            <div className="flex flex-col items-center">
              <button
                type="button"
                onClick={() => setShowOptions((prev) => !prev)}
                className="inline-flex items-center gap-1 text-xs font-medium text-porcelain/75 transition hover:text-porcelain"
              >
                <span>Options</span>
                {showOptions ? (
                  <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                )}
              </button>

              {showOptions && (
                <div className="mt-3 grid w-full grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    type="text"
                    value={chapterTitle}
                    disabled={isWorking}
                    onChange={(e) => setChapterTitle(e.target.value)}
                    placeholder="Chapter title"
                    className="rounded-xl border border-white/15 bg-white/[0.07] px-4 py-2.5 text-xs text-porcelain placeholder:text-porcelain/60 focus:border-[#7fd1bc] focus:outline-none"
                  />
                  <input
                    type="number"
                    min={1}
                    value={pageNumber}
                    disabled={isWorking}
                    onChange={(e) => setPageNumber(e.target.value)}
                    placeholder="Page number"
                    className="font-mono-meta rounded-xl border border-white/15 bg-white/[0.07] px-4 py-2.5 text-xs text-porcelain placeholder:text-porcelain/60 focus:border-[#7fd1bc] focus:outline-none"
                  />
                </div>
              )}
            </div>

            {/* Hairline progress bar */}
            {isWorking && (
              <div className="space-y-2 pt-1">
                <div className="h-0.5 w-full overflow-hidden rounded-full bg-white/15">
                  <div
                    className="h-full rounded-full bg-[#7fd1bc] transition-all duration-500"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
                <p className="text-center text-xs font-medium text-porcelain/85">
                  {STEP_LABELS[step]}
                </p>
              </div>
            )}
          </div>
        )}
      </section>

      {error ? (
        <ErrorAlert
          error={error}
          onRetry={file ? handleScanAndTranslate : undefined}
          onDismiss={() => setError(null)}
        />
      ) : null}

      {/* Minimal porcelain translation sheet */}
      {result && (
        <div className="animate-rise space-y-4">
          {!result.grounded ? (
            <UngroundedNotice topic={result.topic} />
          ) : (
            <article className="surface-porcelain space-y-7 rounded-[2rem] p-7 sm:p-10">
              <header className="flex flex-wrap items-center justify-between gap-4 border-b border-hairline pb-5">
                <h2 className="font-display text-2xl font-semibold text-ink sm:text-3xl">
                  {result.topic}
                </h2>
                <AudioPlayer text={result.explanation_ml} label="Listen" />
              </header>

              <p className="font-ml text-[15px] text-ink sm:text-[17px]">
                {result.explanation_ml}
              </p>

              {result.key_terms.length > 0 && (
                <section className="divide-y divide-hairline border-t border-hairline pt-2">
                  {result.key_terms.map((term, idx) => (
                    <div
                      key={idx}
                      className="flex flex-col gap-1 py-3.5 sm:flex-row sm:items-baseline sm:justify-between sm:gap-4"
                    >
                      <div className="flex flex-wrap items-baseline gap-2.5">
                        <span className="font-display text-base font-semibold text-jade">
                          {term.english}
                        </span>
                        <span className="font-ml text-sm font-medium text-ink">
                          {term.malayalam}
                        </span>
                      </div>
                      {term.definition && (
                        <p className="max-w-xs text-xs text-ink-muted sm:text-right">
                          {term.definition}
                        </p>
                      )}
                    </div>
                  ))}
                </section>
              )}

              <CitationBadges sources={result.sources} grounded={result.grounded} />

              <div className="flex flex-wrap items-center gap-3 pt-1">
                {resultChapterId && (
                  <button
                    type="button"
                    onClick={() => onOpenStudy(resultChapterId)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-obsidian px-5 py-2.5 text-xs font-semibold text-porcelain transition hover:bg-jade"
                  >
                    <span>Summary, Map &amp; Quiz</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleReset}
                  className="text-xs font-semibold text-ink-muted transition hover:text-ink"
                >
                  Scan another page
                </button>
              </div>
            </article>
          )}
        </div>
      )}
    </div>
  );
}
