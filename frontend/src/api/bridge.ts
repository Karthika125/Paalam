import type {
  LanguageBalance,
  LearningLevel,
  LearningRequest,
  RetrieveResponseData,
} from "../types/api";

/** The learning API accepts a topic of at most 200 characters. */
const MAX_TOPIC_CHARS = 200;

/**
 * Single contract bridge between the textbook and learning modules:
 *   student's question    -> topic (falls back to retrieve.data.topic, the section heading)
 *   retrieve.data.content -> textbook_context
 *   retrieve.data.sources -> sources (passed through unchanged; never fabricated)
 *
 * Pass the question the student typed or spoke. Without it the AI explains the whole
 * retrieved section instead of answering the question (seen in the integration run).
 */
export function buildLearningRequestFromRetrieve(
  retrieved: RetrieveResponseData,
  preferences: {
    learning_level: LearningLevel;
    language_balance: LanguageBalance;
  },
  question?: string,
): LearningRequest {
  const asked = (question ?? "").trim().slice(0, MAX_TOPIC_CHARS).trim();
  return {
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
