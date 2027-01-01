/**
 * TypeScript mirrors of the Paalam FastAPI contracts.
 * Authoritative sources:
 *   - backend/app/schemas.py
 *   - backend/app/textbook/schemas.py
 *   - backend/app/learning/schemas.py
 */

export interface Envelope<T> {
  success: boolean;
  data: T | null;
  error: string | null;
}

export interface HealthData {
  status: string;
  service: string;
}

// --- Textbook module (/api/textbook/*) -------------------------------------

export type ChapterStatus = "uploaded" | "processed" | "empty" | "failed";
export type PageSource = "user_provided" | "upload_sequence" | "pdf_page";
export type BlockType = "paragraph" | "heading" | "figure_caption" | "header" | "diagram_label";

export interface SourceRef {
  page: number;
  paragraph_id: string;
  text?: string | null;
}

export interface ParagraphRecord {
  page: number;
  paragraph_id: string;
  heading?: string | null;
  block_type: BlockType;
  text: string;
}

export interface PageSummary {
  page: number;
  page_count: number;
  page_source: PageSource;
  filename: string;
  file_kind: "image" | "pdf";
  ocr_status: "pending" | "ok" | "empty" | "failed";
  char_count: number;
  paragraph_count: number;
  error?: string | null;
}

export interface UploadResponseData {
  chapter_id: string;
  title?: string | null;
  page: number;
  page_source: PageSource;
  filename: string;
  file_kind: "image" | "pdf";
  size_bytes: number;
  status: ChapterStatus;
  total_pages: number;
}

export interface ProcessRequest {
  chapter_id: string;
}

export interface ProcessResponseData {
  chapter_id: string;
  status: ChapterStatus;
  pages_processed: number;
  pages_empty: number;
  pages_failed: number;
  paragraphs_extracted: number;
  chunks_indexed: number;
  ocr_backend: string;
  embedding_backend?: string | null;
  warnings: string[];
}

export interface RetrieveRequest {
  chapter_id: string;
  query: string;
  top_k?: number;
}

export interface RetrieveResponseData {
  chapter_id: string;
  topic: string;
  content: string;
  sources: SourceRef[];
  embedding_backend?: string | null;
}

export interface ChapterInfoData {
  chapter_id: string;
  title?: string | null;
  status: ChapterStatus;
  pages: PageSummary[];
  paragraphs: ParagraphRecord[];
  chunk_count: number;
  ocr_backend?: string | null;
  embedding_backend?: string | null;
  warnings: string[];
  created_at: string;
  updated_at: string;
}

// --- Learning module (/api/learning/*) -------------------------------------

export type LanguageBalance = "malayalam_heavy" | "balanced" | "english_heavy";
export type LearningLevel = "beginner" | "intermediate" | "advanced";

export interface KeyTerm {
  english: string;
  malayalam: string;
  definition?: string | null;
}

export interface WorkedExample {
  title: string;
  steps: string[];
  takeaway?: string | null;
}

export interface VisualNode {
  id: string;
  label_en: string;
  label_ml?: string | null;
}

export interface VisualEdge {
  source: string;
  target: string;
  label?: string | null;
}

export interface ConceptVisual {
  type: "concept_map";
  title: string;
  nodes: VisualNode[];
  edges: VisualEdge[];
}

export interface GlossaryTerm {
  english: string;
  malayalam: string;
}

export interface LearningRequest {
  topic: string;
  textbook_context: string;
  sources: SourceRef[];
  learning_level: LearningLevel;
  language_balance: LanguageBalance;
  /** Key terms from this topic's explanation, so later views reuse the same Malayalam words. */
  glossary?: GlossaryTerm[];
}

export interface QuizGenerateRequest extends LearningRequest {
  num_questions?: number;
  short_answer_count?: number;
}

export interface OfflinePackRequest extends QuizGenerateRequest {}

export interface ExplainResponse {
  topic: string;
  explanation_ml: string;
  key_terms: KeyTerm[];
  summary: string[];
  examples: WorkedExample[];
  sources: SourceRef[];
  grounded: boolean;
  language_balance: LanguageBalance;
}

export interface SummariseResponse {
  topic: string;
  summary: string[];
  key_points: string[];
  takeaway?: string | null;
  sources: SourceRef[];
  grounded: boolean;
}

export interface ExamplesResponse {
  topic: string;
  examples: WorkedExample[];
  concept_visual?: ConceptVisual | null;
  sources: SourceRef[];
  grounded: boolean;
}

export interface QuizQuestion {
  id: string;
  type: "mcq" | "short";
  question: string;
  question_ml: string;
  options: string[];
  correct_index?: number | null;
  model_answer?: string | null;
  explanation_ml: string;
}

export interface QuizResponse {
  topic: string;
  questions: QuizQuestion[];
  sources: SourceRef[];
  grounded: boolean;
}

export interface StudentAnswer {
  question_id: string;
  selected_index?: number | null;
  answer_text?: string | null;
}

export interface QuizEvaluateRequest {
  topic: string;
  questions: QuizQuestion[];
  answers: StudentAnswer[];
}

export interface QuestionResult {
  question_id: string;
  correct: boolean;
  score: number;
  feedback_ml: string;
  correct_answer: string;
}

export interface AdaptRequest {
  score_percent: number;
}

export interface AdaptResponse {
  score_percent: number;
  language_balance: LanguageBalance;
  learning_level: LearningLevel;
  extra_examples: boolean;
  rule: string;
}

export interface QuizEvaluateResponse {
  topic: string;
  score_percent: number;
  correct_count: number;
  total: number;
  results: QuestionResult[];
  adaptation: AdaptResponse;
}

export interface OfflinePack {
  pack_version: number;
  generated_at: string;
  topic: string;
  language_balance: LanguageBalance;
  learning_level: LearningLevel;
  explanation: ExplainResponse;
  examples: ExamplesResponse;
  quiz: QuizResponse;
  sources: SourceRef[];
}

// --- Speech module (/api/speech/*) -----------------------------------------

export interface TranscribeResponse {
  text: string;
  language: string;
}

export interface SynthesizeRequest {
  text: string;
  voice?: string | null;
}

export interface SynthesizeResponse {
  audio_base64: string;
  mime_type: string;
  sample_rate: number;
}
