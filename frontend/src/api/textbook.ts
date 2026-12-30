import { apiRequest, isMockModeEnabled, mockEnvelopeDelay } from "./client";
import { MOCK_CHAPTER, MOCK_HEALTH, MOCK_PROCESS, MOCK_RETRIEVE, MOCK_UPLOAD } from "./mocks/fixtures";
import type {
  ChapterInfoData,
  HealthData,
  ProcessResponseData,
  RetrieveRequest,
  RetrieveResponseData,
  UploadResponseData,
} from "../types/api";

export interface UploadPageParams {
  file: File;
  chapter_id?: string;
  chapter_title?: string;
  page?: number;
}

export async function checkHealth(): Promise<HealthData> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay(MOCK_HEALTH, 150);
  }
  return apiRequest<HealthData>("/api/health", { method: "GET", timeoutMs: 8_000 });
}

export async function uploadTextbookPage(params: UploadPageParams): Promise<UploadResponseData> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay({
      ...MOCK_UPLOAD,
      chapter_id: params.chapter_id?.trim() || MOCK_UPLOAD.chapter_id,
      title: params.chapter_title?.trim() || MOCK_UPLOAD.title,
      page: params.page ?? MOCK_UPLOAD.page,
      filename: params.file.name,
      size_bytes: params.file.size,
      file_kind: params.file.type === "application/pdf" ? "pdf" : "image",
    });
  }

  const form = new FormData();
  form.append("file", params.file);
  if (params.chapter_id?.trim()) form.append("chapter_id", params.chapter_id.trim());
  if (params.chapter_title?.trim()) form.append("chapter_title", params.chapter_title.trim());
  if (params.page !== undefined && Number.isFinite(params.page)) {
    form.append("page", String(params.page));
  }

  return apiRequest<UploadResponseData>("/api/textbook/upload", {
    method: "POST",
    body: form,
  });
}

export async function processTextbookChapter(chapter_id: string): Promise<ProcessResponseData> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay({ ...MOCK_PROCESS, chapter_id }, 650);
  }
  return apiRequest<ProcessResponseData>("/api/textbook/process", {
    method: "POST",
    body: { chapter_id },
    timeoutMs: 120_000,
  });
}

export async function retrieveTextbookPassages(req: RetrieveRequest): Promise<RetrieveResponseData> {
  if (isMockModeEnabled()) {
    const queryLower = req.query.toLowerCase();
    const matchesCell =
      queryLower.includes("cell") ||
      queryLower.includes("membrane") ||
      queryLower.includes("lipid") ||
      queryLower.includes("permeable") ||
      queryLower.includes("കോശ");
    if (!matchesCell) {
      return mockEnvelopeDelay({
        chapter_id: req.chapter_id,
        topic: req.query,
        content: "",
        sources: [],
        embedding_backend: "local_tfidf (mock)",
      });
    }
    return mockEnvelopeDelay({
      ...MOCK_RETRIEVE,
      chapter_id: req.chapter_id,
      topic: req.query.trim() || MOCK_RETRIEVE.topic,
    });
  }

  return apiRequest<RetrieveResponseData>("/api/textbook/retrieve", {
    method: "POST",
    body: {
      chapter_id: req.chapter_id,
      query: req.query,
      top_k: req.top_k ?? 3,
    },
  });
}

export async function getTextbookChapter(chapter_id: string): Promise<ChapterInfoData> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay({ ...MOCK_CHAPTER, chapter_id }, 220);
  }
  return apiRequest<ChapterInfoData>(`/api/textbook/${encodeURIComponent(chapter_id)}`, {
    method: "GET",
  });
}
