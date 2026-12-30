export { API_BASE_URL, ApiError, isMockModeEnabled, setMockModeOverride } from "./client";
export { buildLearningRequestFromRetrieve } from "./bridge";
export {
  checkHealth,
  getTextbookChapter,
  processTextbookChapter,
  retrieveTextbookPassages,
  uploadTextbookPage,
} from "./textbook";
export {
  buildOfflinePack,
  computeAdaptation,
  evaluateQuiz,
  explainTopic,
  generateQuiz,
  getTopicExamples,
  summariseTopic,
} from "./learning";
export { synthesizeSpeech, transcribeAudio } from "./speech";
