import { CheckCircle2, Loader2, Sparkles, XCircle } from "lucide-react";
import { useState } from "react";
import { evaluateQuiz } from "../../api";
import { LANGUAGE_BALANCE_LABELS, LEARNING_LEVEL_LABELS } from "../../lib/labels";
import type {
  AdaptResponse,
  QuizEvaluateResponse,
  QuizQuestion,
  StudentAnswer,
} from "../../types/api";
import { ErrorAlert } from "../ui/ErrorAlert";

interface QuizRunnerProps {
  topic: string;
  questions: QuizQuestion[];
  isOnline: boolean;
  onAdapted?: (adaptation: AdaptResponse) => void;
}

function countMcq(questions: QuizQuestion[]): number {
  return questions.filter((q) => q.type === "mcq").length;
}

function evaluateLocallyOffline(
  topic: string,
  questions: QuizQuestion[],
  answers: StudentAnswer[],
): QuizEvaluateResponse {
  const answerMap = new Map(answers.map((a) => [a.question_id, a]));
  let correctCount = 0;

  const results = questions.map((q) => {
    const ans = answerMap.get(q.id);
    if (q.type === "mcq") {
      const correct = ans?.selected_index === q.correct_index;
      if (correct) {
        correctCount += 1;
      }
      return {
        question_id: q.id,
        correct,
        score: correct ? 1 : 0,
        feedback_ml: q.explanation_ml,
        correct_answer:
          q.correct_index !== null && q.correct_index !== undefined
            ? q.options[q.correct_index]
            : "",
      };
    }

    const attempted = Boolean((ans?.answer_text ?? "").trim());
    return {
      question_id: q.id,
      correct: false,
      score: attempted ? 0.5 : 0,
      feedback_ml: `ഓഫ്‌ലൈൻ മോഡ്: മാതൃകാ ഉത്തരവുമായി ഒത്തുനോക്കൂ. ${q.explanation_ml}`,
      correct_answer: q.model_answer ?? "",
    };
  });

  // Offline, only MCQs can be marked, so the score (and any adaptation) comes from them.
  // With no MCQs the score just reflects attempted short answers and the profile is left alone.
  const mcqCount = countMcq(questions);
  const scorePercent = mcqCount
    ? Math.round((correctCount / mcqCount) * 100)
    : Math.round((results.reduce((sum, r) => sum + r.score, 0) / (questions.length || 1)) * 100);

  const adaptation: AdaptResponse =
    scorePercent < 40
      ? {
          score_percent: scorePercent,
          language_balance: "malayalam_heavy",
          learning_level: "beginner",
          extra_examples: true,
          rule: "Below 40%: more Malayalam, simpler explanations and additional examples.",
        }
      : scorePercent > 70
        ? {
            score_percent: scorePercent,
            language_balance: "english_heavy",
            learning_level: "advanced",
            extra_examples: false,
            rule: "Above 70%: more English, keeping Malayalam support where needed.",
          }
        : {
            score_percent: scorePercent,
            language_balance: "balanced",
            learning_level: "intermediate",
            extra_examples: false,
            rule: "40 to 70%: balanced Malayalam and English explanation.",
          };

  return {
    topic,
    score_percent: scorePercent,
    correct_count: correctCount,
    total: questions.length,
    results,
    adaptation,
  };
}

export function QuizRunner({ topic, questions, isOnline, onAdapted }: QuizRunnerProps) {
  const [mcqPicks, setMcqPicks] = useState<Record<string, number>>({});
  const [shortAnswers, setShortAnswers] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [evaluation, setEvaluation] = useState<QuizEvaluateResponse | null>(null);
  const [adapted, setAdapted] = useState(false);

  const handleSubmit = async () => {
    setError(null);
    setSubmitting(true);

    const answers: StudentAnswer[] = questions.map((q) =>
      q.type === "mcq"
        ? {
            question_id: q.id,
            selected_index: mcqPicks[q.id] ?? null,
          }
        : {
            question_id: q.id,
            answer_text: (shortAnswers[q.id] ?? "").trim() || null,
          },
    );

    try {
      const result = isOnline
        ? await evaluateQuiz({ topic, questions, answers })
        : evaluateLocallyOffline(topic, questions, answers);
      // Offline with no MCQs nothing could be marked, so do not change the student's level.
      const canAdapt = isOnline || countMcq(questions) > 0;
      setEvaluation(result);
      setAdapted(canAdapt);
      if (canAdapt) onAdapted?.(result.adaptation);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const resetQuiz = () => {
    setMcqPicks({});
    setShortAnswers({});
    setEvaluation(null);
    setAdapted(false);
    setError(null);
  };

  const resultById = new Map(evaluation?.results.map((r) => [r.question_id, r]) ?? []);

  return (
    <div className="space-y-4">
      {evaluation && (
        <div className="surface-obsidian animate-rise rounded-[2rem] p-6 text-porcelain sm:p-8">
          <div className="flex flex-wrap items-end justify-between gap-4 border-b border-white/10 pb-5">
            <div>
              <p className="font-mono-meta text-[10px] tracking-[0.2em] text-[#7fd1bc] uppercase">
                Assessment Complete {!isOnline ? "· Local Offline Mode" : ""}
              </p>
              <div className="mt-2 flex items-baseline gap-3">
                <p className="font-display text-5xl font-normal text-porcelain">
                  {Math.round(evaluation.score_percent)}%
                </p>
                <span className="font-mono-meta text-xs text-porcelain/80">
                  {evaluation.correct_count} / {evaluation.total} correct
                </span>
              </div>
            </div>
            <button
              type="button"
              onClick={resetQuiz}
              className="rounded-full border border-white/20 bg-white/5 px-4 py-2 text-xs font-medium text-porcelain transition hover:bg-porcelain hover:text-obsidian"
            >
              Retake quiz
            </button>
          </div>
          <div className="mt-5 flex items-start gap-3 text-xs">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-[#e5a86e]" aria-hidden="true" />
            {adapted ? (
              <div className="space-y-1">
                <p className="font-medium text-porcelain">
                  Adapted next lesson to{" "}
                  <span className="text-[#7fd1bc]">
                    {LANGUAGE_BALANCE_LABELS[evaluation.adaptation.language_balance].en}
                  </span>{" "}
                  · {LEARNING_LEVEL_LABELS[evaluation.adaptation.learning_level]}
                </p>
                <p className="text-porcelain/80">{evaluation.adaptation.rule}</p>
              </div>
            ) : (
              <p className="text-porcelain/80">
                Written answers can only be marked online, so your learning level was not changed.
                Compare your answers with the model answers below.
              </p>
            )}
          </div>
        </div>
      )}

      {error ? (
        <ErrorAlert error={error} onRetry={handleSubmit} onDismiss={() => setError(null)} />
      ) : null}

      {questions.map((q, index) => {
        const res = resultById.get(q.id);
        return (
          <article
            key={q.id}
            className="surface-porcelain rounded-[1.75rem] p-6 sm:p-7"
          >
            <div className="mb-4 flex items-center justify-between gap-2">
              <span className="font-mono-meta text-[10px] tracking-[0.18em] text-ink-subtle uppercase">
                Question {String(index + 1).padStart(2, "0")} ·{" "}
                {q.type === "mcq" ? "Choice" : "Written"}
              </span>
              {res && (
                <span
                  className={`font-mono-meta inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] tracking-wider uppercase ${
                    res.correct
                      ? "bg-jade-mist text-jade"
                      : "bg-crimson-soft text-crimson"
                  }`}
                >
                  {res.correct ? (
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  ) : (
                    <XCircle className="h-3 w-3" aria-hidden="true" />
                  )}
                  {res.correct ? "Correct" : "Review"}
                </span>
              )}
            </div>

            <p className="text-[15px] font-semibold text-ink">{q.question}</p>
            <p className="font-ml mt-1 text-sm text-ink-muted">{q.question_ml}</p>

            {q.type === "mcq" ? (
              <div className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {q.options.map((opt, optIdx) => {
                  const selected = mcqPicks[q.id] === optIdx;
                  const isCorrectOption = Boolean(evaluation && q.correct_index === optIdx);
                  const isWrongSelected = Boolean(evaluation && selected && !res?.correct);

                  return (
                    <button
                      key={optIdx}
                      type="button"
                      disabled={Boolean(evaluation)}
                      onClick={() => setMcqPicks((prev) => ({ ...prev, [q.id]: optIdx }))}
                      className={`flex items-center gap-3 rounded-2xl border px-4 py-3 text-left text-sm transition ${
                        isCorrectOption
                          ? "border-jade bg-jade-mist font-semibold text-jade"
                          : isWrongSelected
                            ? "border-crimson bg-crimson-soft text-crimson"
                            : selected
                              ? "border-obsidian bg-obsidian text-porcelain"
                              : "border-hairline bg-canvas/60 text-ink hover:border-hairline-strong hover:bg-porcelain"
                      }`}
                    >
                      <span
                        className={`font-mono-meta flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] ${
                          selected && !evaluation
                            ? "bg-porcelain/15 text-porcelain"
                            : "bg-porcelain text-ink-muted ring-1 ring-hairline"
                        }`}
                      >
                        {String.fromCharCode(65 + optIdx)}
                      </span>
                      <span>{opt}</span>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="mt-5">
                <textarea
                  rows={3}
                  disabled={Boolean(evaluation)}
                  value={shortAnswers[q.id] ?? ""}
                  onChange={(e) =>
                    setShortAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                  }
                  placeholder="Write your response in English or Malayalam…"
                  className="font-ml w-full rounded-2xl border border-hairline-strong bg-canvas/50 px-4 py-3 text-sm text-ink placeholder:text-ink-subtle focus:border-jade focus:bg-porcelain focus:outline-none disabled:opacity-70"
                />
              </div>
            )}

            {res && (
              <div className="mt-5 space-y-1.5 border-t border-hairline pt-4 text-xs">
                <p className="font-semibold text-ink">
                  Reference answer:{" "}
                  <span className="font-normal text-jade">{res.correct_answer}</span>
                </p>
                <p className="font-ml text-ink-muted">{res.feedback_ml}</p>
              </div>
            )}
          </article>
        );
      })}

      {!evaluation && (
        <div className="pt-1">
          <button
            type="button"
            onClick={handleSubmit}
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-obsidian px-7 py-3.5 text-sm font-medium text-porcelain shadow-md transition hover:bg-jade disabled:opacity-60 sm:w-auto"
          >
            {submitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            <span>{submitting ? "Evaluating answers..." : "Submit quiz"}</span>
          </button>
        </div>
      )}
    </div>
  );
}
