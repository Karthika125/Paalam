import { CloudOff, Trash2, Volume2 } from "lucide-react";
import { useState } from "react";
import { CitationBadges } from "../components/citations/CitationBadges";
import { QuizRunner } from "../components/quiz/QuizRunner";
import { AudioPlayer } from "../components/speech/AudioPlayer";
import { ConceptMap } from "../components/visual/ConceptMap";
import type { StoredOfflinePack } from "../lib/db";
import { LANGUAGE_BALANCE_LABELS, LEARNING_LEVEL_LABELS } from "../lib/labels";
import type { AdaptResponse } from "../types/api";

interface OfflinePageProps {
  packs: StoredOfflinePack[];
  isOnline: boolean;
  onDeletePack: (id: string) => Promise<void>;
  onAdapted: (adaptation: AdaptResponse) => void;
}

export function OfflinePage({ packs, isOnline, onDeletePack, onAdapted }: OfflinePageProps) {
  const [selectedId, setSelectedId] = useState<string | null>(packs[0]?.id ?? null);
  const active = packs.find((p) => p.id === selectedId) ?? packs[0] ?? null;

  return (
    <div className="mx-auto max-w-4xl space-y-7 pt-2 sm:pt-4">
      <div className="animate-rise text-center">
        <h1 className="font-display text-3xl font-semibold text-ink sm:text-4xl">
          Vault
        </h1>
      </div>

      {packs.length === 0 ? (
        <div className="surface-porcelain flex flex-col items-center justify-center rounded-[2rem] p-12 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-linen text-brass">
            <CloudOff className="h-5 w-5" aria-hidden="true" />
          </span>
          <p className="font-display mt-4 text-2xl text-ink">Nothing archived yet.</p>
          <p className="mt-1 max-w-sm text-xs text-ink-muted">
            Save any topic from the Study Canvas while online to keep explanations, audio, and quizzes available without internet.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Archive shelf */}
          <div className="space-y-2.5 lg:col-span-4">
            {packs.map((item) => {
              const selected = active?.id === item.id;
              return (
                <article
                  key={item.id}
                  onClick={() => setSelectedId(item.id)}
                  className={`cursor-pointer rounded-[1.5rem] p-4 transition ${
                    selected
                      ? "surface-obsidian text-porcelain"
                      : "surface-porcelain hover:-translate-y-0.5 hover:border-jade/30"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-display truncate text-2xl">
                        {item.pack.topic}
                      </p>
                      <p
                        className={`font-mono-meta mt-1 text-[10px] tracking-wider uppercase ${
                          selected ? "text-porcelain/80" : "text-ink-subtle"
                        }`}
                      >
                        {LANGUAGE_BALANCE_LABELS[item.pack.language_balance].en} ·{" "}
                        {LEARNING_LEVEL_LABELS[item.pack.learning_level]}
                      </p>
                      <div className="mt-3 flex flex-wrap items-center gap-2 text-[10px]">
                        <span className={selected ? "text-porcelain/75" : "text-ink-subtle"}>
                          {new Date(item.saved_at).toLocaleDateString()}
                        </span>
                        {item.audio && (
                          <span
                            className={`font-mono-meta inline-flex items-center gap-1 rounded-full px-2 py-0.5 ${
                              selected
                                ? "bg-white/10 text-[#7fd1bc]"
                                : "bg-jade-mist text-jade"
                            }`}
                          >
                            <Volume2 className="h-3 w-3" aria-hidden="true" />
                            Audio
                          </span>
                        )}
                      </div>
                    </div>
                    <button
                      type="button"
                      aria-label={`Delete ${item.pack.topic}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        void onDeletePack(item.id);
                      }}
                      className={`rounded-full p-1.5 transition ${
                        selected
                          ? "text-porcelain/75 hover:bg-white/15 hover:text-porcelain"
                          : "text-ink-subtle hover:bg-crimson-soft hover:text-crimson"
                      }`}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </article>
              );
            })}
          </div>

          {/* Active pack reader */}
          {active && (
            // Keyed by pack so audio and quiz answers never carry over to another pack.
            <div key={active.id} className="animate-rise space-y-5 lg:col-span-8">
              <section className="surface-porcelain space-y-6 rounded-[2rem] p-7 sm:p-9">
                <header className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline pb-4">
                  <div>
                    <p className="font-mono-meta text-[10px] tracking-[0.2em] text-brass uppercase">
                      Pack v{active.pack.pack_version} · {active.chapter_id}
                    </p>
                    <h2 className="font-display mt-1 text-3xl text-ink">{active.pack.topic}</h2>
                  </div>
                  {(active.audio || isOnline) && (
                    <AudioPlayer
                      text={active.pack.explanation.explanation_ml}
                      cachedAudio={active.audio}
                      label={active.audio ? "Play cached audio" : "Listen"}
                    />
                  )}
                </header>

                <p className="font-ml max-w-[66ch] text-[15px] text-ink sm:text-base">
                  {active.pack.explanation.explanation_ml}
                </p>

                {active.pack.explanation.key_terms.length > 0 && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {active.pack.explanation.key_terms.map((term, idx) => (
                      <div
                        key={idx}
                        className="rounded-2xl border border-hairline bg-canvas/65 p-4"
                      >
                        <div className="flex flex-wrap items-baseline justify-between gap-1.5">
                          <span className="font-display text-xl text-jade">{term.english}</span>
                          <span className="font-ml text-sm font-semibold text-ink">
                            {term.malayalam}
                          </span>
                        </div>
                        {term.definition && (
                          <p className="mt-1 text-xs text-ink-muted">{term.definition}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                <CitationBadges
                  sources={active.pack.sources}
                  grounded={active.pack.explanation.grounded}
                />
              </section>

              {active.pack.examples.concept_visual && (
                <ConceptMap visual={active.pack.examples.concept_visual} />
              )}

              {active.pack.quiz.questions.length > 0 && (
                <section className="space-y-3">
                  <h3 className="font-mono-meta text-[10px] tracking-[0.2em] text-ink-subtle uppercase">
                    Offline Assessment
                  </h3>
                  <QuizRunner
                    topic={active.pack.topic}
                    questions={active.pack.quiz.questions}
                    isOnline={isOnline}
                    onAdapted={onAdapted}
                  />
                </section>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
