import type {
  LanguageBalance,
  LearningLevel,
  LearningRequest,
  RetrieveResponseData,
} from "../types/api";

/**
 * Single contract bridge between the textbook and learning modules:
 *   retrieve.data.content -> textbook_context
 *   retrieve.data.topic   -> topic
 *   retrieve.data.sources -> sources (passed through unchanged; never fabricated)
 */
export function buildLearningRequestFromRetrieve(
  retrieved: RetrieveResponseData,
  preferences: {
    learning_level: LearningLevel;
    language_balance: LanguageBalance;
  },
): LearningRequest {
  return {
    topic: retrieved.topic,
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
