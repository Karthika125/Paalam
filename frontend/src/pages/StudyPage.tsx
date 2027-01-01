import {
  ArrowRight,
  Download,
  Loader2,
  Mic,
  MicOff,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  buildLearningRequestFromRetrieve,
  buildOfflinePack,
  explainTopic,
  generateQuiz,
  getTopicExamples,
  retrieveTextbookPassages,
  summariseTopic,
  synthesizeSpeech,
} from "../api";
import { CitationBadges } from "../components/citations/CitationBadges";
import { UngroundedNotice } from "../components/citations/UngroundedNotice";
import { QuizRunner } from "../components/quiz/QuizRunner";
import { AudioPlayer } from "../components/speech/AudioPlayer";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import { LoadingCard } from "../components/ui/LoadingCard";
import { ConceptMap } from "../components/visual/ConceptMap";
import { useVoiceRecorder } from "../hooks/useVoiceRecorder";
import type { LearningProfile, SavedChapterEntry, StoredOfflinePack } from "../lib/db";
import { LANGUAGE_BALANCE_LABELS } from "../lib/labels";
import type {
  AdaptResponse,
  ExamplesResponse,
  ExplainResponse,
  QuizResponse,
  RetrieveResponseData,
  SummariseResponse,
} from "../types/api";

type StudyTab = "explain" | "summary" | "examples" | "quiz";
type LoadingKey = StudyTab | "retrieve";

interface StudyPageProps {
  chapters: SavedChapterEntry[];
  initialChapterId?: string | null;
  profile: LearningProfile;
  isOnline: boolean;
  onAdapted: (adaptation: AdaptResponse) => void;
  onSavePack: (entry: StoredOfflinePack) => Promise<void>;
}

export function StudyPage({
  chapters,
  initialChapterId,
  profile,
  isOnline,
  onAdapted,
  onSavePack,
}: StudyPageProps) {
  const [chapterId, setChapterId] = useState(
    initialChapterId || chapters[0]?.chapter_id || "",
  );
  const [query, setQuery] = useState("");
  const [activeTab, setActiveTab] = useState<StudyTab>("explain");

  const [retrieved, setRetrieved] = useState<RetrieveResponseData | null>(null);
  // The question behind `retrieved`, sent as the lesson topic for every view.
  const [askedQuestion, setAskedQuestion] = useState("");
  const [explainData, setExplainData] = useState<ExplainResponse | null>(null);
  const [summaryData, setSummaryData] = useState<SummariseResponse | null>(null);
  const [examplesData, setExamplesData] = useState<ExamplesResponse | null>(null);
  const [quizData, setQuizData] = useState<QuizResponse | null>(null);

  // Loading is tracked per view so one request finishing does not hide another's spinner.
  const [loading, setLoading] = useState<Partial<Record<LoadingKey, boolean>>>({});
  const isLoading = (key: LoadingKey) => Boolean(loading[key]);
  const setLoadingFor = (key: LoadingKey, value: boolean) =>
    setLoading((prev) => ({ ...prev, [key]: value }));
  // Bumped on every new search; responses from an older search are ignored.
  const searchGeneration = useRef(0);
  const [savingPack, setSavingPack] = useState(false);
  const [packSavedMessage, setPackSavedMessage] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  // Follow the chapter chosen in Scan or Library only when that choice changes,
  // so the student can still pick another chapter in the dropdown.
  useEffect(() => {
    if (initialChapterId) setChapterId(initialChapterId);
  }, [initialChapterId]);

  useEffect(() => {
    if (!chapterId && chapters[0]?.chapter_id) {
      setChapterId(chapters[0].chapter_id);
    }
  }, [chapters, chapterId]);

  const handleVoiceTranscript = useCallback((text: string) => {
    setQuery(text);
  }, []);

  const voice = useVoiceRecorder(handleVoiceTranscript);

  const runRetrieveAndExplain = async (e?: FormEvent) => {
    e?.preventDefault();
    const targetChapter = chapterId.trim();
    const trimmedQuery = query.trim();

    if (!targetChapter) {
      setError("Select or enter a chapter ID first (upload a page in Library).");
      return;
    }
    if (!trimmedQuery) {
      setError("Enter a science topic or question to study.");
      return;
    }

    const generation = ++searchGeneration.current;
    setError(null);
    setPackSavedMessage(null);
    // Clear the old passages so a failed search is retried as a search, not as the old topic.
    setRetrieved(null);
    setExplainData(null);
    setSummaryData(null);
    setExamplesData(null);
    setQuizData(null);
    setActiveTab("explain");
    setLoading({ retrieve: true });

    try {
      const ret = await retrieveTextbookPassages({
        chapter_id: targetChapter,
        query: trimmedQuery,
        top_k: 3,
      });
      if (generation !== searchGeneration.current) return;
      setRetrieved(ret);
      setAskedQuestion(trimmedQuery);

      setLoading((prev) => ({ ...prev, retrieve: false, explain: true }));
      const learningReq = buildLearningRequestFromRetrieve(
        ret,
        {
          learning_level: profile.learning_level,
          language_balance: profile.language_balance,
        },
        trimmedQuery,
      );
      const explained = await explainTopic(learningReq);
      if (generation !== searchGeneration.current) return;
      setExplainData(explained);
    } catch (err) {
      if (generation === searchGeneration.current) setError(err);
    } finally {
      if (generation === searchGeneration.current) {
        setLoading((prev) => ({ ...prev, retrieve: false, explain: false }));
      }
    }
  };

  const loadTab = async (tab: StudyTab) => {
    setActiveTab(tab);
    if (!retrieved || isLoading(tab)) return;

    if (tab === "explain" && explainData) return;
    if (tab === "summary" && summaryData) return;
    if (tab === "examples" && examplesData) return;
    if (tab === "quiz" && quizData) return;

    const generation = searchGeneration.current;
    setError(null);
    setLoadingFor(tab, true);
    const req = buildLearningRequestFromRetrieve(
      retrieved,
      {
        learning_level: profile.learning_level,
        language_balance: profile.language_balance,
      },
      askedQuestion,
      explainData?.grounded ? explainData.key_terms : undefined,
    );

    try {
      if (tab === "explain") {
        const data = await explainTopic(req);
        if (generation === searchGeneration.current) setExplainData(data);
      } else if (tab === "summary") {
        const data = await summariseTopic(req);
        if (generation === searchGeneration.current) setSummaryData(data);
      } else if (tab === "examples") {
        const data = await getTopicExamples(req);
        if (generation === searchGeneration.current) setExamplesData(data);
      } else if (tab === "quiz") {
        const data = await generateQuiz({ ...req, num_questions: 4, short_answer_count: 1 });
        if (generation === searchGeneration.current) setQuizData(data);
      }
    } catch (err) {
      if (generation === searchGeneration.current) setError(err);
    } finally {
      if (generation === searchGeneration.current) setLoadingFor(tab, false);
    }
  };

  const handleSaveOfflinePack = async () => {
    if (!retrieved) return;
    setError(null);
    setPackSavedMessage(null);
    setSavingPack(true);

    try {
      const req = buildLearningRequestFromRetrieve(
        retrieved,
        {
          learning_level: profile.learning_level,
          language_balance: profile.language_balance,
        },
        askedQuestion,
        explainData?.grounded ? explainData.key_terms : undefined,
      );
      const pack = await buildOfflinePack({ ...req, num_questions: 3, short_answer_count: 1 });

      let cachedAudio = null;
      if (pack.explanation.grounded && pack.explanation.explanation_ml.trim()) {
        try {
          cachedAudio = await synthesizeSpeech({
            text: pack.explanation.explanation_ml.slice(0, 1200),
          });
        } catch {
          cachedAudio = null;
        }
      }

      const id = `${retrieved.chapter_id}::${pack.topic.toLowerCase()}::${Date.now()}`;
      await onSavePack({
        id,
        chapter_id: retrieved.chapter_id,
        pack,
        audio: cachedAudio,
        saved_at: new Date().toISOString(),
      });

      setPackSavedMessage(
        cachedAudio
          ? "Saved to Offline Vault with Malayalam audio cached."
          : "Saved to Offline Vault (audio skipped or unavailable).",
      );
    } catch (err) {
      setError(err);
    } finally {
      setSavingPack(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-7 pt-2 sm:pt-4">
      {/* Header */}
      <div className="animate-rise text-center">
        <h1 className="font-display text-3xl font-semibold text-ink sm:text-4xl">
          Study
        </h1>
      </div>

      {/* Sculptural Obsidian Ask Console */}
      <section className="surface-obsidian animate-rise-delay-1 rounded-[2rem] p-5 text-porcelain sm:p-7">
        <form onSubmit={runRetrieveAndExplain} className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 border-b border-white/10 pb-3">
            <span className="font-mono-meta text-[10px] tracking-[0.18em] text-porcelain/80 uppercase">
              Active Folio
            </span>
            {chapters.length > 0 ? (
              <select
                value={chapterId}
                onChange={(e) => setChapterId(e.target.value)}
                className="rounded-full border border-white/15 bg-white/[0.06] px-3.5 py-1 text-xs font-medium text-porcelain focus:border-[#7fd1bc] focus:outline-none"
              >
                {chapters.map((ch) => (
                  <option key={ch.chapter_id} value={ch.chapter_id} className="bg-obsidian text-porcelain">
                    {ch.title || ch.chapter_id} ({ch.status})
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={chapterId}
                onChange={(e) => setChapterId(e.target.value)}
                placeholder="Enter chapter_id"
                className="font-mono-meta rounded-full border border-white/20 bg-white/[0.08] px-3.5 py-1 text-xs text-porcelain placeholder:text-porcelain/65 focus:border-[#7fd1bc] focus:outline-none"
              />
            )}
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask anything from this chapter… e.g. Cell Membrane"
              className="font-ml min-w-0 flex-1 bg-transparent py-2 text-lg text-porcelain placeholder:text-porcelain/60 focus:outline-none sm:text-xl"
            />
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={voice.toggleRecording}
                title={
                  voice.state === "recording"
                    ? "Stop recording & transcribe"
                    : "Ask with voice (16 kHz WAV)"
                }
                aria-label={voice.state === "recording" ? "Stop recording" : "Start voice input"}
                className={`relative flex h-11 w-11 shrink-0 items-center justify-center rounded-full transition ${
                  voice.state === "recording"
                    ? "bg-crimson text-white shadow-[0_0_0_6px_rgba(159,42,32,0.3)]"
                    : "border border-white/15 bg-white/[0.06] text-porcelain hover:border-[#7fd1bc] hover:text-[#7fd1bc]"
                }`}
              >
                {voice.state === "transcribing" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : voice.state === "recording" ? (
                  <MicOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Mic className="h-4 w-4" aria-hidden="true" />
                )}
              </button>

              <button
                type="submit"
                disabled={isLoading("retrieve") || isLoading("explain")}
                className="inline-flex h-11 shrink-0 items-center gap-2 rounded-full bg-porcelain px-5 text-xs font-semibold text-obsidian transition hover:bg-[#7fd1bc] disabled:opacity-50"
              >
                {isLoading("retrieve") ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <>
                    <span>Explain</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </>
                )}
              </button>
            </div>
          </div>

          {voice.state === "recording" && (
            <p className="font-mono-meta text-[11px] text-[#f59f96]">
              ● Recording in memory (16 kHz mono WAV · never stored) — tap mic to stop.
            </p>
          )}
          {voice.state === "transcribing" && (
            <p className="font-mono-meta text-[11px] text-[#7fd1bc]">Transcribing speech…</p>
          )}
          {voice.error && <ErrorAlert error={voice.error} onDismiss={voice.clearError} />}
        </form>
      </section>

      {packSavedMessage && (
        <div
          role="status"
          className="animate-rise rounded-2xl border border-jade/20 bg-jade-mist/70 px-5 py-3 text-sm font-medium text-jade"
        >
          {packSavedMessage}
        </div>
      )}

      {error ? (
        <ErrorAlert
          error={error}
          onRetry={() => (retrieved ? loadTab(activeTab) : runRetrieveAndExplain())}
          onDismiss={() => setError(null)}
        />
      ) : null}

      {/* Minimal segmented underline tabs + save pack action */}
      {retrieved && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline pb-2">
            <nav aria-label="Learning views" className="flex gap-1 overflow-x-auto sm:gap-2">
              {(
                [
                  { id: "explain", label: "Explain" },
                  { id: "summary", label: "Summary" },
                  { id: "examples", label: "Examples & Map" },
                  { id: "quiz", label: "Quiz" },
                ] as const
              ).map(({ id, label }) => {
                const active = activeTab === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => loadTab(id)}
                    className={`relative shrink-0 rounded-full px-4 py-2 text-xs font-medium transition sm:text-sm ${
                      active
                        ? "bg-obsidian text-porcelain"
                        : "text-ink-muted hover:bg-linen hover:text-ink"
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </nav>

            {retrieved.content.trim() && (
              <button
                type="button"
                onClick={handleSaveOfflinePack}
                disabled={savingPack}
                className="inline-flex items-center gap-1.5 rounded-full border border-brass/30 bg-brass-soft px-4 py-2 text-xs font-semibold text-brass transition hover:bg-brass hover:text-porcelain disabled:opacity-50"
              >
                {savingPack ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                <span>{savingPack ? "Archiving..." : "Save to Vault"}</span>
              </button>
            )}
          </div>

          {(isLoading("retrieve") || isLoading(activeTab)) && (
            <LoadingCard
              label={
                isLoading("retrieve")
                  ? "Searching textbook passages"
                  : activeTab === "explain"
                    ? "Composing bilingual explanation"
                    : activeTab === "summary"
                      ? "Distilling key takeaways"
                      : activeTab === "examples"
                        ? "Mapping concepts and worked examples"
                        : "Preparing adaptive quiz"
              }
              lines={4}
            />
          )}

          {/* Explain sheet */}
          {activeTab === "explain" && explainData && !isLoading("explain") && (
            <div className="animate-rise space-y-5">
              {!explainData.grounded ? (
                <UngroundedNotice topic={explainData.topic} />
              ) : (
                <article className="surface-porcelain space-y-7 rounded-[2rem] p-7 sm:p-10">
                  <header className="flex flex-wrap items-start justify-between gap-4 border-b border-hairline pb-5">
                    <div>
                      <p className="font-mono-meta text-[10px] tracking-[0.2em] text-jade uppercase">
                        Explanation · {LANGUAGE_BALANCE_LABELS[explainData.language_balance].en}
                      </p>
                      <h2 className="font-display mt-1 text-3xl text-ink sm:text-4xl">
                        {explainData.topic}
                      </h2>
                    </div>
                    <AudioPlayer text={explainData.explanation_ml} label="Listen in Malayalam" />
                  </header>

                  <p className="font-ml max-w-[68ch] text-[15px] text-ink sm:text-[17px]">
                    {explainData.explanation_ml}
                  </p>

                  {explainData.key_terms.length > 0 && (
                    <section className="space-y-3">
                      <h3 className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
                        Bilingual Lexicon
                      </h3>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {explainData.key_terms.map((term, idx) => (
                          <div
                            key={idx}
                            className="rounded-2xl border border-hairline bg-canvas/65 p-4 transition hover:border-jade/35"
                          >
                            <div className="flex flex-wrap items-baseline justify-between gap-2">
                              <span className="font-display text-xl text-jade">{term.english}</span>
                              <span className="font-ml text-sm font-semibold text-ink">
                                {term.malayalam}
                              </span>
                            </div>
                            {term.definition && (
                              <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">
                                {term.definition}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    </section>
                  )}

                  {explainData.summary.length > 0 && (
                    <section className="space-y-2.5 border-t border-hairline pt-5">
                      <h3 className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
                        Key Recap
                      </h3>
                      <ul className="font-ml space-y-2 text-sm text-ink">
                        {explainData.summary.map((point, idx) => (
                          <li key={idx} className="flex gap-3">
                            <span className="font-mono-meta mt-1 text-[11px] text-brass">
                              {String(idx + 1).padStart(2, "0")}
                            </span>
                            <span>{point}</span>
                          </li>
                        ))}
                      </ul>
                    </section>
                  )}

                  <CitationBadges sources={explainData.sources} grounded={explainData.grounded} />
                </article>
              )}
            </div>
          )}

          {/* Summary sheet */}
          {activeTab === "summary" && summaryData && !isLoading("summary") && (
            <div className="animate-rise">
              {!summaryData.grounded ? (
                <UngroundedNotice topic={summaryData.topic} />
              ) : (
                <article className="surface-porcelain space-y-6 rounded-[2rem] p-7 sm:p-10">
                  <header className="border-b border-hairline pb-4">
                    <p className="font-mono-meta text-[10px] tracking-[0.2em] text-jade uppercase">
                      Distilled Brief
                    </p>
                    <h2 className="font-display mt-1 text-3xl text-ink sm:text-4xl">
                      {summaryData.topic}
                    </h2>
                  </header>

                  {summaryData.summary.length > 0 && (
                    <ul className="font-ml max-w-[66ch] space-y-2.5 text-[15px] text-ink">
                      {summaryData.summary.map((line, idx) => (
                        <li key={idx} className="flex gap-3">
                          <span className="font-mono-meta mt-1 text-[11px] text-jade">
                            {String(idx + 1).padStart(2, "0")}
                          </span>
                          <span>{line}</span>
                        </li>
                      ))}
                    </ul>
                  )}

                  {summaryData.key_points.length > 0 && (
                    <div className="rounded-2xl bg-canvas p-5">
                      <p className="font-mono-meta mb-3 text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
                        Essential Facts
                      </p>
                      <ul className="font-ml space-y-2 text-sm text-ink">
                        {summaryData.key_points.map((pt, idx) => (
                          <li key={idx} className="flex gap-2.5">
                            <span className="text-brass">·</span>
                            <span>{pt}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {summaryData.takeaway && (
                    <blockquote className="border-l-2 border-brass pl-4 text-sm text-ink">
                      <span className="font-mono-meta mr-2 text-[10px] tracking-wider text-brass uppercase">
                        Takeaway
                      </span>
                      <span className="font-ml">{summaryData.takeaway}</span>
                    </blockquote>
                  )}

                  <CitationBadges sources={summaryData.sources} grounded={summaryData.grounded} />
                </article>
              )}
            </div>
          )}

          {/* Examples & Concept Map */}
          {activeTab === "examples" && examplesData && !isLoading("examples") && (
            <div className="animate-rise space-y-5">
              {!examplesData.grounded ? (
                <UngroundedNotice topic={examplesData.topic} />
              ) : (
                <>
                  {examplesData.examples.map((ex, idx) => (
                    <article
                      key={idx}
                      className="surface-porcelain space-y-4 rounded-[2rem] p-7 sm:p-9"
                    >
                      <p className="font-mono-meta text-[10px] tracking-[0.2em] text-brass uppercase">
                        Worked Example {String(idx + 1).padStart(2, "0")}
                      </p>
                      <h3 className="font-display text-3xl text-ink">{ex.title}</h3>
                      <ol className="font-ml max-w-[66ch] space-y-3 text-sm text-ink sm:text-[15px]">
                        {ex.steps.map((step, sIdx) => (
                          <li key={sIdx} className="flex gap-3">
                            <span className="font-mono-meta mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-linen text-[11px] text-ink">
                              {sIdx + 1}
                            </span>
                            <span>{step}</span>
                          </li>
                        ))}
                      </ol>
                      {ex.takeaway && (
                        <p className="border-t border-hairline pt-4 text-xs font-medium text-jade">
                          {ex.takeaway}
                        </p>
                      )}
                    </article>
                  ))}

                  {examplesData.concept_visual && (
                    <ConceptMap visual={examplesData.concept_visual} />
                  )}

                  <CitationBadges
                    sources={examplesData.sources}
                    grounded={examplesData.grounded}
                  />
                </>
              )}
            </div>
          )}

          {/* Quiz */}
          {activeTab === "quiz" && quizData && !isLoading("quiz") && (
            <div className="animate-rise space-y-4">
              {!quizData.grounded || quizData.questions.length === 0 ? (
                <UngroundedNotice topic={quizData.topic} />
              ) : (
                <>
                  <CitationBadges sources={quizData.sources} grounded={quizData.grounded} />
                  <QuizRunner
                    topic={quizData.topic}
                    questions={quizData.questions}
                    isOnline={isOnline}
                    onAdapted={onAdapted}
                  />
                </>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
