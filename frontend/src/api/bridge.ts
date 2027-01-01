import type {
  KeyTerm,
  LanguageBalance,
  LearningLevel,
  LearningRequest,
  RetrieveResponseData,
} from "../types/api";

/** The learning API accepts a topic of at most 200 characters and 30 glossary terms. */
const MAX_TOPIC_CHARS = 200;
const MAX_GLOSSARY_TERMS = 30;

/**
 * Single contract bridge between the textbook and learning modules:
 *   student's question    -> topic (falls back to retrieve.data.topic, the section heading)
 *   retrieve.data.content -> textbook_context
 *   retrieve.data.sources -> sources (passed through unchanged; never fabricated)
 *
 * Pass the question the student typed or spoke. Without it the AI explains the whole
 * retrieved section instead of answering the question (seen in the integration run).
 *
 * Pass the explanation's key terms as `glossary` for the summary, examples, quiz and offline
 * pack, so each English term keeps the same Malayalam word on every screen.
 */
export function buildLearningRequestFromRetrieve(
  retrieved: RetrieveResponseData,
  preferences: {
    learning_level: LearningLevel;
    language_balance: LanguageBalance;
  },
  question?: string,
  glossary?: KeyTerm[],
): LearningRequest {
  const asked = (question ?? "").trim().slice(0, MAX_TOPIC_CHARS).trim();
  const terms = (glossary ?? [])
    .filter((term) => term.english.trim() && term.malayalam.trim())
    .slice(0, MAX_GLOSSARY_TERMS)
    .map((term) => ({ english: term.english.trim(), malayalam: term.malayalam.trim() }));
  return {
    ...(terms.length ? { glossary: terms } : {}),
    topic: asked || retrieved.topic,
    textbook_context: retrieved.content,
    sources: retrieved.sources.map((src) => ({
      page: src.page,
      paragraph_id: src.paragraph_id,
      ...(src.text !== undefined ? { text: src.text } : {}),
    })),
    learning_level: preferences.learning_level,
    language_balance: preferences.language_balance,
  };
}
