import { apiRequest, isMockModeEnabled, mockEnvelopeDelay } from "./client";
import {
  MOCK_EXAMPLES,
  MOCK_EXPLAIN,
  MOCK_OFFLINE_PACK,
  MOCK_QUIZ,
  MOCK_SUMMARISE,
  mockAdapt,
  mockEvaluate,
} from "./mocks/fixtures";
import type {
  AdaptResponse,
  ExamplesResponse,
  ExplainResponse,
  LearningRequest,
  OfflinePack,
  OfflinePackRequest,
  QuizEvaluateRequest,
  QuizEvaluateResponse,
  QuizGenerateRequest,
  QuizResponse,
  SummariseResponse,
} from "../types/api";

export async function explainTopic(req: LearningRequest): Promise<ExplainResponse> {
  if (isMockModeEnabled()) {
    if (!req.textbook_context.trim()) {
      return mockEnvelopeDelay({
        topic: req.topic,
        explanation_ml: "ലഭ്യമായ പാഠഭാഗങ്ങളിൽ ഈ വിഷയത്തെക്കുറിച്ചുള്ള വിവരങ്ങൾ കണ്ടെത്താനായില്ല.",
        key_terms: [],
        summary: [],
        examples: [],
        sources: [],
        grounded: false,
        language_balance: req.language_balance,
      });
    }
    return mockEnvelopeDelay({
      ...MOCK_EXPLAIN,
      topic: req.topic,
      sources: req.sources,
      language_balance: req.language_balance,
    });
  }

  return apiRequest<ExplainResponse>("/api/learning/explain", {
    method: "POST",
    body: req,
  });
}

export async function summariseTopic(req: LearningRequest): Promise<SummariseResponse> {
  if (isMockModeEnabled()) {
    if (!req.textbook_context.trim()) {
      return mockEnvelopeDelay({
        topic: req.topic,
        summary: [],
        key_points: [],
        takeaway: null,
        sources: [],
        grounded: false,
      });
    }
    return mockEnvelopeDelay({
      ...MOCK_SUMMARISE,
      topic: req.topic,
      sources: req.sources,
    });
  }

  return apiRequest<SummariseResponse>("/api/learning/summarise", {
    method: "POST",
    body: req,
  });
}

export async function getTopicExamples(req: LearningRequest): Promise<ExamplesResponse> {
  if (isMockModeEnabled()) {
    if (!req.textbook_context.trim()) {
      return mockEnvelopeDelay({
        topic: req.topic,
        examples: [],
        concept_visual: null,
        sources: [],
        grounded: false,
      });
    }
    return mockEnvelopeDelay({
      ...MOCK_EXAMPLES,
      topic: req.topic,
      sources: req.sources,
    });
  }

  return apiRequest<ExamplesResponse>("/api/learning/examples", {
    method: "POST",
    body: req,
  });
}

export async function generateQuiz(req: QuizGenerateRequest): Promise<QuizResponse> {
  if (isMockModeEnabled()) {
    if (!req.textbook_context.trim()) {
      return mockEnvelopeDelay({
        topic: req.topic,
        questions: [],
        sources: [],
        grounded: false,
      });
    }
    const maxCount = Math.min(req.num_questions ?? 3, MOCK_QUIZ.questions.length);
    return mockEnvelopeDelay({
      ...MOCK_QUIZ,
      topic: req.topic,
      questions: MOCK_QUIZ.questions.slice(0, maxCount),
      sources: req.sources,
    });
  }

  return apiRequest<QuizResponse>("/api/learning/quiz/generate", {
    method: "POST",
    body: req,
  });
}

export async function evaluateQuiz(req: QuizEvaluateRequest): Promise<QuizEvaluateResponse> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay(mockEvaluate(req.topic, req.questions, req.answers), 350);
  }
  return apiRequest<QuizEvaluateResponse>("/api/learning/quiz/evaluate", {
    method: "POST",
    body: req,
  });
}

export async function computeAdaptation(score_percent: number): Promise<AdaptResponse> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay(mockAdapt(score_percent), 120);
  }
  return apiRequest<AdaptResponse>("/api/learning/adapt", {
    method: "POST",
    body: { score_percent },
  });
}

export async function buildOfflinePack(req: OfflinePackRequest): Promise<OfflinePack> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay(
      {
        ...MOCK_OFFLINE_PACK,
        generated_at: new Date().toISOString(),
        topic: req.topic,
        language_balance: req.language_balance,
        learning_level: req.learning_level,
        sources: req.sources,
      },
      650,
    );
  }

  return apiRequest<OfflinePack>("/api/learning/offline-pack", {
    method: "POST",
    body: req,
    timeoutMs: 90_000,
  });
}
