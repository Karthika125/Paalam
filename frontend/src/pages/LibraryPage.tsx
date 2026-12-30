import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  FileText,
  Loader2,
  RefreshCw,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  getTextbookChapter,
  processTextbookChapter,
  uploadTextbookPage,
} from "../api";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import type { SavedChapterEntry } from "../lib/db";
import type { ChapterInfoData } from "../types/api";

interface LibraryPageProps {
  chapters: SavedChapterEntry[];
  onSaveChapter: (entry: SavedChapterEntry) => Promise<void>;
  onRemoveChapter: (chapterId: string) => Promise<void>;
  onStudyChapter: (chapterId: string) => void;
}

export function LibraryPage({
  chapters,
  onSaveChapter,
  onRemoveChapter,
  onStudyChapter,
}: LibraryPageProps) {
  const [file, setFile] = useState<File | null>(null);
  const [chapterId, setChapterId] = useState("");
  const [chapterTitle, setChapterTitle] = useState("");
  const [pageNumber, setPageNumber] = useState("");
  const [uploading, setUploading] = useState(false);
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [loadingDetailId, setLoadingDetailId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [activeDetail, setActiveDetail] = useState<ChapterInfoData | null>(null);

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a textbook page image or text-based PDF first.");
      return;
    }

    setError(null);
    setStatusMessage(null);
    setUploading(true);
    try {
      const parsedPage = pageNumber.trim() ? Number(pageNumber.trim()) : undefined;
      if (parsedPage !== undefined && (!Number.isInteger(parsedPage) || parsedPage < 1)) {
        setError("Page number must be a positive whole number.");
        return;
      }

      const uploaded = await uploadTextbookPage({
        file,
        chapter_id: chapterId.trim() || undefined,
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

      setChapterId(uploaded.chapter_id);
      setFile(null);
      setPageNumber("");
      setStatusMessage(
        `Added “${uploaded.filename}” (page ${uploaded.page}) to ${uploaded.chapter_id}. Process the chapter to run OCR and build the search index.`,
      );
    } catch (err) {
      setError(err);
    } finally {
      setUploading(false);
    }
  };

  const handleProcess = async (id: string) => {
    setError(null);
    setStatusMessage(null);
    setProcessingId(id);
    try {
      const processed = await processTextbookChapter(id);
      const existing = chapters.find((c) => c.chapter_id === id);
      await onSaveChapter({
        chapter_id: processed.chapter_id,
        title: existing?.title,
        status: processed.status,
        total_pages: Math.max(
          existing?.total_pages ?? 0,
          processed.pages_processed + processed.pages_empty + processed.pages_failed,
        ),
        updated_at: new Date().toISOString(),
      });
      setStatusMessage(
        `Indexed ${processed.pages_processed} page(s): ${processed.paragraphs_extracted} paragraphs, ${processed.chunks_indexed} chunks (${processed.embedding_backend ?? "default"}).`,
      );
      await handleInspect(id);
    } catch (err) {
      setError(err);
    } finally {
      setProcessingId(null);
    }
  };

  const handleInspect = async (id: string) => {
    setError(null);
    setLoadingDetailId(id);
    try {
      const info = await getTextbookChapter(id);
      setActiveDetail(info);
      await onSaveChapter({
        chapter_id: info.chapter_id,
        title: info.title,
        status: info.status,
        total_pages: info.pages.reduce((sum, p) => sum + p.page_count, 0),
        updated_at: info.updated_at,
      });
    } catch (err) {
      setError(err);
    } finally {
      setLoadingDetailId(null);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-7 pt-2 sm:pt-4">
      {/* Header */}
      <div className="animate-rise text-center">
        <h1 className="font-display text-3xl font-semibold text-ink sm:text-4xl">
          Library
        </h1>
      </div>

      {/* Architectural upload folio */}
      <section className="surface-porcelain animate-rise-delay-1 rounded-[2rem] p-6 sm:p-8">
        <form onSubmit={handleUpload} className="space-y-5">
          <label className="group relative flex cursor-pointer flex-col items-center justify-center rounded-[1.5rem] bg-canvas/70 px-6 py-10 text-center transition hover:bg-jade-mist/40">
            {/* Registration corner marks */}
            <span className="pointer-events-none absolute top-3 left-3 h-3 w-3 border-t border-l border-ink/25 transition group-hover:border-jade" />
            <span className="pointer-events-none absolute top-3 right-3 h-3 w-3 border-t border-r border-ink/25 transition group-hover:border-jade" />
            <span className="pointer-events-none absolute bottom-3 left-3 h-3 w-3 border-b border-l border-ink/25 transition group-hover:border-jade" />
            <span className="pointer-events-none absolute right-3 bottom-3 h-3 w-3 border-r border-b border-ink/25 transition group-hover:border-jade" />

            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-porcelain text-jade shadow-xs ring-1 ring-hairline transition group-hover:scale-105 group-hover:bg-obsidian group-hover:text-porcelain">
              <Upload className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="font-display mt-4 text-2xl text-ink">
              {file ? file.name : "Drop a textbook page or tap to scan"}
            </span>
            <span className="font-mono-meta mt-1 text-[11px] text-ink-subtle">
              {file
                ? `${(file.size / 1024).toFixed(1)} KB · Ready to upload`
                : "Mobile camera capture supported"}
            </span>
            <input
              type="file"
              accept="image/*,application/pdf"
              capture="environment"
              className="sr-only"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                // Clear so the same file can be picked again after an upload.
                e.target.value = "";
              }}
            />
          </label>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <label className="space-y-1.5">
              <span className="font-mono-meta text-[10px] tracking-[0.16em] text-ink-subtle uppercase">
                Chapter Title
              </span>
              <input
                type="text"
                value={chapterTitle}
                onChange={(e) => setChapterTitle(e.target.value)}
                placeholder="Cell: The Unit of Life"
                className="w-full rounded-xl border border-hairline-strong bg-porcelain px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-subtle focus:border-jade focus:outline-none"
              />
            </label>
            <label className="space-y-1.5">
              <span className="font-mono-meta text-[10px] tracking-[0.16em] text-ink-subtle uppercase">
                Chapter ID (Optional)
              </span>
              <input
                type="text"
                value={chapterId}
                onChange={(e) => setChapterId(e.target.value)}
                placeholder="Auto-generated"
                className="font-mono-meta w-full rounded-xl border border-hairline-strong bg-porcelain px-3.5 py-2.5 text-xs text-ink placeholder:text-ink-subtle focus:border-jade focus:outline-none"
              />
            </label>
            <label className="space-y-1.5">
              <span className="font-mono-meta text-[10px] tracking-[0.16em] text-ink-subtle uppercase">
                Page Number
              </span>
              <input
                type="number"
                min={1}
                value={pageNumber}
                onChange={(e) => setPageNumber(e.target.value)}
                placeholder="e.g. 12"
                className="font-mono-meta w-full rounded-xl border border-hairline-strong bg-porcelain px-3.5 py-2.5 text-xs text-ink placeholder:text-ink-subtle focus:border-jade focus:outline-none"
              />
            </label>
          </div>

          <button
            type="submit"
            disabled={uploading || !file}
            className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-obsidian px-6 py-3 text-sm font-medium text-porcelain transition hover:bg-jade disabled:cursor-not-allowed disabled:opacity-40 sm:w-auto"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Upload className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{uploading ? "Uploading folio..." : "Upload page"}</span>
          </button>
        </form>
      </section>

      {statusMessage && (
        <div
          role="status"
          className="animate-rise flex items-start gap-3 rounded-2xl border border-jade/20 bg-jade-mist/70 p-4 text-sm text-jade"
        >
          <CheckCircle2 className="mt-0.5 h-4.5 w-4.5 shrink-0" aria-hidden="true" />
          <p>{statusMessage}</p>
        </div>
      )}

      {error ? <ErrorAlert error={error} onDismiss={() => setError(null)} /> : null}

      {/* Ledger of chapters */}
      <section className="surface-porcelain animate-rise-delay-2 rounded-[2rem] p-6 sm:p-8">
        <div className="mb-4 flex items-center justify-between border-b border-hairline pb-3">
          <h2 className="font-display text-2xl text-ink">Saved Folios</h2>
          <span className="font-mono-meta text-[11px] text-ink-subtle">
            {String(chapters.length).padStart(2, "0")} total
          </span>
        </div>

        {chapters.length === 0 ? (
          <p className="py-6 text-center text-sm text-ink-muted">
            Uploaded chapters are tracked locally in IndexedDB and synced with the backend when queried.
          </p>
        ) : (
          <div className="divide-y divide-hairline">
            {chapters.map((ch, idx) => {
              const isProcessing = processingId === ch.chapter_id;
              const isInspecting = loadingDetailId === ch.chapter_id;
              return (
                <article
                  key={ch.chapter_id}
                  className="flex flex-wrap items-center justify-between gap-4 py-4"
                >
                  <div className="flex min-w-0 items-center gap-4">
                    <span className="font-mono-meta text-xs text-ink-subtle">
                      {String(idx + 1).padStart(2, "0")}
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-ink">
                          {ch.title || ch.chapter_id}
                        </h3>
                        <span
                          className={`font-mono-meta inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] tracking-wider uppercase ${
                            ch.status === "processed"
                              ? "bg-jade-mist text-jade"
                              : ch.status === "failed"
                                ? "bg-crimson-soft text-crimson"
                                : "bg-ochre-soft text-ochre"
                          }`}
                        >
                          <span
                            className={`h-1.5 w-1.5 rounded-full ${
                              ch.status === "processed"
                                ? "bg-jade"
                                : ch.status === "failed"
                                  ? "bg-crimson"
                                  : "bg-ochre"
                            }`}
                          />
                          {ch.status}
                        </span>
                      </div>
                      <p className="font-mono-meta mt-0.5 text-[11px] text-ink-subtle">
                        {ch.chapter_id} · {ch.total_pages} page{ch.total_pages === 1 ? "" : "s"}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleProcess(ch.chapter_id)}
                      disabled={isProcessing}
                      className="inline-flex items-center gap-1.5 rounded-full border border-hairline-strong bg-porcelain px-3.5 py-1.5 text-xs font-medium text-ink transition hover:border-jade hover:text-jade disabled:opacity-50"
                    >
                      {isProcessing ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <Wand2 className="h-3.5 w-3.5 text-jade" aria-hidden="true" />
                      )}
                      {isProcessing ? "Indexing..." : "Process"}
                    </button>

                    <button
                      type="button"
                      onClick={() => handleInspect(ch.chapter_id)}
                      disabled={isInspecting}
                      className="inline-flex items-center gap-1.5 rounded-full border border-hairline bg-canvas px-3.5 py-1.5 text-xs font-medium text-ink-muted transition hover:text-ink disabled:opacity-50"
                    >
                      {isInspecting ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      Inspect
                    </button>

                    <button
                      type="button"
                      onClick={() => onStudyChapter(ch.chapter_id)}
                      className="inline-flex items-center gap-1 rounded-full bg-obsidian px-3.5 py-1.5 text-xs font-medium text-porcelain transition hover:bg-jade"
                    >
                      Study
                      <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>

                    <button
                      type="button"
                      aria-label={`Remove ${ch.chapter_id}`}
                      onClick={() => onRemoveChapter(ch.chapter_id)}
                      className="rounded-full p-2 text-ink-subtle transition hover:bg-crimson-soft hover:text-crimson"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      {/* Extracted chapter reader sheet */}
      {activeDetail && (
        <section className="surface-porcelain animate-rise rounded-[2rem] p-6 sm:p-8">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-3 border-b border-hairline pb-4">
            <div>
              <p className="font-mono-meta text-[10px] tracking-[0.18em] text-jade uppercase">
                Folio Inspector
              </p>
              <h3 className="font-display mt-1 text-2xl text-ink">
                {activeDetail.title || activeDetail.chapter_id}
              </h3>
              <p className="font-mono-meta mt-0.5 text-[11px] text-ink-subtle">
                OCR {activeDetail.ocr_backend || "pending"} · Embed{" "}
                {activeDetail.embedding_backend || "pending"} · {activeDetail.chunk_count} chunks
              </p>
            </div>
            <button
              type="button"
              onClick={() => setActiveDetail(null)}
              className="rounded-full border border-hairline px-3 py-1 text-xs font-medium text-ink-muted hover:text-ink"
            >
              Close
            </button>
          </div>

          {activeDetail.warnings.length > 0 && (
            <div className="mb-5 rounded-2xl border border-ochre/25 bg-ochre-soft p-4 text-xs text-ochre">
              {activeDetail.warnings.map((w, idx) => (
                <p key={idx} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{w}</span>
                </p>
              ))}
            </div>
          )}

          {activeDetail.pages.length > 0 && (
            <div className="mb-5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {activeDetail.pages.map((p) => (
                <div
                  key={`${p.page}-${p.filename}`}
                  className="flex items-center gap-3 rounded-2xl bg-canvas px-4 py-3 text-xs"
                >
                  <FileText className="h-4 w-4 shrink-0 text-jade" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-ink">
                      p.{p.page}
                      {p.page_count > 1 ? `–${p.page + p.page_count - 1}` : ""} · {p.filename}
                    </p>
                    <p className="font-mono-meta text-[10px] text-ink-subtle">
                      OCR {p.ocr_status} · {p.paragraph_count} paragraphs
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeDetail.paragraphs.length > 0 && (
            <div className="max-h-80 space-y-2.5 overflow-y-auto pr-1">
              {activeDetail.paragraphs.map((para) => (
                <div
                  key={`${para.page}-${para.paragraph_id}`}
                  className="rounded-2xl border border-hairline bg-canvas/55 p-4 text-xs"
                >
                  <p className="font-mono-meta mb-1.5 text-[10px] tracking-[0.14em] text-jade uppercase">
                    p.{para.page}:{para.paragraph_id} · {para.block_type}
                  </p>
                  <p className="leading-relaxed text-ink">{para.text}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
