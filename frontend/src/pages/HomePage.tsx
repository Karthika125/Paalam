import { ArrowUpRight, BookOpen, Camera, CloudOff, Mic } from "lucide-react";
import { useState } from "react";
import type { LearningProfile, SavedChapterEntry } from "../lib/db";
import { LANGUAGE_BALANCE_LABELS, LEARNING_LEVEL_LABELS } from "../lib/labels";

export type AppTab = "home" | "library" | "study" | "offline" | "settings";

interface HomePageProps {
  profile: LearningProfile;
  chapters: SavedChapterEntry[];
  offlinePackCount: number;
  mockMode: boolean;
  onNavigate: (tab: AppTab, chapterId?: string) => void;
}

const SPECIMEN_TERMS = [
  { en: "Cell Membrane", ml: "കോശസ്തരം", note: "Selectively permeable bilayer" },
  { en: "Osmosis", ml: "ഓസ്മോസിസ്", note: "Diffusion of water across a membrane" },
  { en: "Homeostasis", ml: "ഹോമിയോസ്റ്റാസിസ്", note: "Internal balance of living systems" },
];

export function HomePage({
  profile,
  chapters,
  offlinePackCount,
  mockMode,
  onNavigate,
}: HomePageProps) {
  const [specimenIdx, setSpecimenIdx] = useState(0);
  const balanceInfo = LANGUAGE_BALANCE_LABELS[profile.language_balance];
  const specimen = SPECIMEN_TERMS[specimenIdx];

  const spectrumPos =
    profile.language_balance === "malayalam_heavy"
      ? "12%"
      : profile.language_balance === "balanced"
        ? "50%"
        : "88%";

  return (
    <div className="space-y-6">
      {/* Asymmetric Editorial Bento Hero */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Porcelain Editorial Statement */}
        <section className="surface-porcelain animate-rise flex flex-col justify-between rounded-[2rem] p-7 sm:p-10 lg:col-span-8">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-mono-meta text-[10px] font-medium tracking-[0.2em] text-jade uppercase">
                Kerala Plus One · Bilingual Edition
              </span>
              {mockMode && (
                <span className="font-mono-meta rounded-full bg-brass-soft px-2.5 py-0.5 text-[10px] tracking-wider text-brass uppercase">
                  Preview Data
                </span>
              )}
            </div>

            <h1 className="font-display mt-5 text-[2.25rem] leading-[1.08] font-semibold text-ink sm:text-[3.25rem]">
              Science, bridged in{" "}
              <span className="text-jade">two</span> quiet languages.
            </h1>

            <p className="font-ml mt-5 max-w-xl text-sm text-ink-muted sm:text-[15px]">
              ഇംഗ്ലീഷ് സയൻസ് പാഠഭാഗങ്ങൾ തെളിവുകളുടെ അടിസ്ഥാനത്തിൽ ലളിതമായ മലയാളത്തിലേക്ക് മാറ്റൂ — പ്രധാന ശാസ്ത്രീയ പദങ്ങൾ അതേപടി നിലനിർത്തിക്കൊണ്ട്.
            </p>
          </div>

          <div className="mt-8 flex flex-wrap items-center gap-3 border-t border-hairline pt-6">
            <button
              type="button"
              onClick={() => onNavigate("study")}
              className="group inline-flex items-center gap-2.5 rounded-full bg-obsidian px-6 py-3 text-sm font-medium text-porcelain transition hover:bg-jade"
            >
              <span>Open Study Canvas</span>
              <ArrowUpRight className="h-4 w-4 transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => onNavigate("library")}
              className="inline-flex items-center gap-2 rounded-full border border-hairline-strong bg-transparent px-5 py-3 text-sm font-medium text-ink transition hover:border-jade/50 hover:bg-jade-mist/50"
            >
              <Camera className="h-4 w-4 text-jade" aria-hidden="true" />
              <span>Scan a page</span>
            </button>
          </div>
        </section>

        {/* Right: Deep Obsidian Language Spectrum Anchor */}
        <aside className="surface-obsidian animate-rise-delay-1 flex flex-col justify-between rounded-[2rem] p-7 text-porcelain lg:col-span-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="font-mono-meta text-[10px] tracking-[0.2em] text-porcelain/75 uppercase">
                Adaptive Bridge
              </p>
              <p className="font-display mt-2 text-3xl font-normal text-porcelain">
                {balanceInfo.en}
              </p>
              <p className="font-ml mt-0.5 text-xs text-porcelain/80">{balanceInfo.ml}</p>
            </div>
            <span className="font-mono-meta rounded-full border border-white/15 bg-white/5 px-2.5 py-1 text-[10px] tracking-wider text-porcelain/80 uppercase">
              {LEARNING_LEVEL_LABELS[profile.learning_level]}
            </span>
          </div>

          {/* Language Balance Spectrum */}
          <div className="my-7 space-y-2.5">
            <div className="relative h-1.5 rounded-full bg-white/12">
              <div
                className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-[#d28d52] to-[#3aa088] transition-all duration-500"
                style={{ width: spectrumPos }}
              />
              <span
                className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-obsidian bg-porcelain shadow-md transition-all duration-500"
                style={{ left: spectrumPos }}
              />
            </div>
            <div className="flex items-center justify-between text-[11px] text-porcelain/75">
              <span className="font-ml">മലയാളം</span>
              <span>Balanced</span>
              <span>English</span>
            </div>
          </div>

          {/* Interactive specimen switcher */}
          <button
            type="button"
            onClick={() => setSpecimenIdx((prev) => (prev + 1) % SPECIMEN_TERMS.length)}
            className="group w-full rounded-2xl border border-white/10 bg-white/[0.04] p-4 text-left transition hover:border-white/20 hover:bg-white/[0.07]"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono-meta text-[10px] tracking-[0.16em] text-[#e5a86e] uppercase">
                Term Specimen · 0{specimenIdx + 1}/03
              </span>
              <span className="text-[10px] text-porcelain/75 transition group-hover:text-porcelain">
                Tap to cycle
              </span>
            </div>
            <p className="font-display mt-2 text-2xl text-porcelain">{specimen.en}</p>
            <p className="font-ml text-sm text-[#7fd1bc]">{specimen.ml}</p>
            <p className="mt-1 text-[11px] text-porcelain/75">{specimen.note}</p>
          </button>
        </aside>
      </div>

      {/* Lower Sculptural Index Row */}
      <div className="animate-rise-delay-2 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <button
          type="button"
          onClick={() => onNavigate("library")}
          className="surface-porcelain group flex items-center justify-between rounded-[1.5rem] p-5 text-left transition duration-200 hover:-translate-y-0.5 hover:border-jade/30"
        >
          <div>
            <p className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
              01 · Chapters
            </p>
            <p className="font-display mt-1.5 text-3xl text-ink">{String(chapters.length).padStart(2, "0")}</p>
            <p className="text-xs text-ink-muted">Indexed textbook folios</p>
          </div>
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-linen text-jade transition group-hover:bg-jade group-hover:text-porcelain">
            <BookOpen className="h-4.5 w-4.5" aria-hidden="true" />
          </span>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("study")}
          className="surface-porcelain group flex items-center justify-between rounded-[1.5rem] p-5 text-left transition duration-200 hover:-translate-y-0.5 hover:border-jade/30"
        >
          <div>
            <p className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
              02 · Voice Desk
            </p>
            <p className="font-display mt-1.5 text-3xl text-ink">16 kHz</p>
            <p className="text-xs text-ink-muted">In-memory Malayalam WAV</p>
          </div>
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-linen text-jade transition group-hover:bg-jade group-hover:text-porcelain">
            <Mic className="h-4.5 w-4.5" aria-hidden="true" />
          </span>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("offline")}
          className="surface-porcelain group flex items-center justify-between rounded-[1.5rem] p-5 text-left transition duration-200 hover:-translate-y-0.5 hover:border-brass/40"
        >
          <div>
            <p className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
              03 · Offline Vault
            </p>
            <p className="font-display mt-1.5 text-3xl text-ink">
              {String(offlinePackCount).padStart(2, "0")}
            </p>
            <p className="text-xs text-ink-muted">Saved packs with audio</p>
          </div>
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-linen text-brass transition group-hover:bg-brass group-hover:text-porcelain">
            <CloudOff className="h-4.5 w-4.5" aria-hidden="true" />
          </span>
        </button>
      </div>

      {/* Minimal Chapter Folio Ledger */}
      <section className="surface-porcelain rounded-[2rem] p-6 sm:p-8">
        <div className="mb-4 flex items-end justify-between border-b border-hairline pb-3">
          <div>
            <p className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
              Desk Index
            </p>
            <h2 className="font-display mt-0.5 text-2xl text-ink">Recent Chapters</h2>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("library")}
            className="text-xs font-medium text-jade transition hover:underline"
          >
            Manage all →
          </button>
        </div>

        {chapters.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <p className="font-display text-xl text-ink-muted">Your desk is currently clear.</p>
            <p className="mt-1 max-w-sm text-xs text-ink-subtle">
              Upload a textbook page photograph or PDF in Library to build your first grounded bilingual study sheet.
            </p>
            <button
              type="button"
              onClick={() => onNavigate("library")}
              className="mt-4 rounded-full border border-hairline-strong px-4 py-2 text-xs font-medium text-ink transition hover:border-jade hover:text-jade"
            >
              Add first chapter
            </button>
          </div>
        ) : (
          <ul className="divide-y divide-hairline">
            {chapters.slice(0, 5).map((ch, idx) => (
              <li
                key={ch.chapter_id}
                className="group flex items-center justify-between gap-4 py-3.5"
              >
                <div className="flex min-w-0 items-center gap-4">
                  <span className="font-mono-meta text-xs text-ink-subtle">
                    {String(idx + 1).padStart(2, "0")}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-ink">
                      {ch.title || ch.chapter_id}
                    </p>
                    <p className="font-mono-meta mt-0.5 text-[11px] text-ink-subtle">
                      {ch.chapter_id} · {ch.total_pages}p ·{" "}
                      <span
                        className={
                          ch.status === "processed"
                            ? "text-jade"
                            : ch.status === "failed"
                              ? "text-crimson"
                              : "text-ochre"
                        }
                      >
                        {ch.status}
                      </span>
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate("study", ch.chapter_id)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-full bg-linen px-3.5 py-1.5 text-xs font-medium text-ink transition group-hover:bg-obsidian group-hover:text-porcelain"
                >
                  Open
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
