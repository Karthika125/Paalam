import type {
  AdaptResponse,
  ChapterInfoData,
  ExamplesResponse,
  ExplainResponse,
  HealthData,
  OfflinePack,
  ProcessResponseData,
  QuizEvaluateResponse,
  QuizResponse,
  RetrieveResponseData,
  SummariseResponse,
  UploadResponseData,
} from "../../types/api";

export const MOCK_CHAPTER_ID = "demo-cell-chapter";

export const MOCK_HEALTH: HealthData = {
  status: "ok",
  service: "paalam-backend (mock)",
};

export const MOCK_UPLOAD: UploadResponseData = {
  chapter_id: MOCK_CHAPTER_ID,
  title: "Cell: The Unit of Life",
  page: 12,
  page_source: "user_provided",
  filename: "cell_membrane_p12.png",
  file_kind: "image",
  size_bytes: 284_120,
  status: "uploaded",
  total_pages: 1,
};

export const MOCK_PROCESS: ProcessResponseData = {
  chapter_id: MOCK_CHAPTER_ID,
  status: "processed",
  pages_processed: 1,
  pages_empty: 0,
  pages_failed: 0,
  paragraphs_extracted: 3,
  chunks_indexed: 3,
  ocr_backend: "rapidocr (mock)",
  embedding_backend: "local_tfidf (mock)",
  warnings: [],
};

export const MOCK_CHAPTER: ChapterInfoData = {
  chapter_id: MOCK_CHAPTER_ID,
  title: "Cell: The Unit of Life",
  status: "processed",
  pages: [
    {
      page: 12,
      page_count: 1,
      page_source: "user_provided",
      filename: "cell_membrane_p12.png",
      file_kind: "image",
      ocr_status: "ok",
      char_count: 682,
      paragraph_count: 3,
    },
  ],
  paragraphs: [
    {
      page: 12,
      paragraph_id: "p1",
      heading: "8.5.1 Cell Membrane",
      block_type: "heading",
      text: "8.5.1 Cell Membrane",
    },
    {
      page: 12,
      paragraph_id: "p2",
      heading: "8.5.1 Cell Membrane",
      block_type: "paragraph",
      text: "The cell membrane is composed of lipids that are arranged in a bilayer. The polar heads face the outer sides and the hydrophobic tails face the inner part. It also possesses protein and carbohydrate.",
    },
    {
      page: 12,
      paragraph_id: "p3",
      heading: "8.5.1 Cell Membrane",
      block_type: "paragraph",
      text: "One of the most important functions of the plasma membrane is the transport of molecules across it. The membrane is selectively permeable to some molecules present on either side of it.",
    },
  ],
  chunk_count: 3,
  ocr_backend: "rapidocr (mock)",
  embedding_backend: "local_tfidf (mock)",
  warnings: [],
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

export const MOCK_RETRIEVE: RetrieveResponseData = {
  chapter_id: MOCK_CHAPTER_ID,
  topic: "Cell Membrane",
  content:
    "The cell membrane is composed of lipids that are arranged in a bilayer. The polar heads face the outer sides and the hydrophobic tails face the inner part. Later biochemical investigation showed that the cell membrane also possesses protein and carbohydrate. One of the most important functions of the plasma membrane is the transport of molecules across it. The membrane is selectively permeable to some molecules present on either side of it.",
  sources: [
    {
      page: 12,
      paragraph_id: "p2",
      text: "The cell membrane is composed of lipids that are arranged in a bilayer. The polar heads face the outer sides and the hydrophobic tails face the inner part.",
    },
    {
      page: 12,
      paragraph_id: "p2",
      text: "It also possesses protein and carbohydrate.",
    },
    {
      page: 12,
      paragraph_id: "p3",
      text: "The membrane is selectively permeable to some molecules present on either side of it.",
    },
  ],
  embedding_backend: "local_tfidf (mock)",
};

export const MOCK_EXPLAIN: ExplainResponse = {
  topic: "Cell Membrane",
  explanation_ml:
    "Cell Membrane (കോശസ്തരം) ഒരു കോശത്തെ ചുറ്റി സംരക്ഷിക്കുന്ന നേർത്ത പാളിയാണ്. ഇത് lipid bilayer (കൊഴുപ്പ് തന്മാത്രകളുടെ ഇരട്ട പാളി) ഉപയോഗിച്ചാണ് നിർമ്മിച്ചിരിക്കുന്നത്. ഇതിലെ polar head പുറത്തേക്കും hydrophobic tail ഉള്ളിലേക്കും തിരിഞ്ഞിരിക്കുന്നു. ഇതിൽ protein, carbohydrate എന്നിവയും അടങ്ങിയിട്ടുണ്ട്. ചില തന്മാത്രകളെ മാത്രം കടത്തിവിടുന്നതിനാൽ ഇത് selectively permeable (തിരഞ്ഞെടുത്ത് കടത്തിവിടുന്ന പാളി) ആണ്.",
  key_terms: [
    {
      english: "Cell Membrane",
      malayalam: "കോശസ്തരം",
      definition: "The outer boundary that protects the cell and controls movement of molecules.",
    },
    {
      english: "Lipid Bilayer",
      malayalam: "ലിപിഡ് ഇരട്ട പാളി",
      definition: "Two layers of lipid molecules with outer polar heads and inner hydrophobic tails.",
    },
    {
      english: "Selectively Permeable",
      malayalam: "തിരഞ്ഞെടുത്ത് കടത്തിവിടുന്നത്",
      definition: "Allows only certain molecules to pass across the membrane.",
    },
    {
      english: "Hydrophobic Tail",
      malayalam: "ജലവിരോധമുള്ള വാൽഭാഗം",
      definition: "The inner part of the lipid molecule that stays away from water.",
    },
  ],
  summary: [
    "കോശസ്തരം (Cell Membrane) ലിപിഡുകളുടെ ഇരട്ട പാളിയാൽ (lipid bilayer) നിർമ്മിതമാണ്.",
    "ഇതിൽ protein, carbohydrate എന്നിവയും കാണപ്പെടുന്നു.",
    "Selectively permeable ആയതിനാൽ തിരഞ്ഞെടുത്ത തന്മാത്രകൾ മാത്രം കടന്നുപോകുന്നു.",
  ],
  examples: [
    {
      title: "Selectively Permeable — Daily Analogy",
      steps: [
        "അടുക്കളയിലെ അരിപ്പ (strainer) ചെറിയ കണികകളെ മാത്രം കടത്തിവിടുന്നു.",
        "അതുപോലെ Cell Membrane ആവശ്യമുള്ള തന്മാത്രകളെ മാത്രം കോശത്തിനുള്ളിലേക്കും പുറത്തേക്കും വിടുന്നു.",
      ],
      takeaway: "Selective permeability keeps the inside of the cell balanced.",
    },
  ],
  sources: MOCK_RETRIEVE.sources,
  grounded: true,
  language_balance: "balanced",
};

export const MOCK_SUMMARISE: SummariseResponse = {
  topic: "Cell Membrane",
  summary: [
    "Cell Membrane ലിപിഡ് ഇരട്ട പാളിയും (lipid bilayer) പ്രോട്ടീനും കാർബോഹൈഡ്രേറ്റും ചേർന്നതാണ്.",
    "Polar head പുറംഭാഗത്തേക്കും hydrophobic tail ഉൾഭാഗത്തേക്കും ക്രമീകരിച്ചിരിക്കുന്നു.",
    "തന്മാത്രകളുടെ ഗതാഗതം (transport) നിയന്ത്രിക്കുന്ന selectively permeable പാളിയാണിത്.",
  ],
  key_points: [
    "Composition: Lipids (bilayer), proteins, carbohydrates",
    "Orientation: Polar heads outside, hydrophobic tails inside",
    "Main function: Selective transport of molecules across the membrane",
  ],
  takeaway: "Cell Membrane acts as a selective gate built from a lipid bilayer with proteins and carbohydrates.",
  sources: MOCK_RETRIEVE.sources,
  grounded: true,
};

export const MOCK_EXAMPLES: ExamplesResponse = {
  topic: "Cell Membrane",
  examples: [
    {
      title: "How Lipids Arrange in Water",
      steps: [
        "Lipid തന്മാത്രയ്ക്ക് രണ്ട് ഭാഗങ്ങളുണ്ട്: വെള്ളത്തോട് ഇഷ്ടമുള്ള polar head, വെള്ളത്തിൽ നിന്ന് അകലുന്ന hydrophobic tail.",
        "കോശത്തിനകത്തും പുറത്തും വെള്ളം ഉള്ളതിനാൽ polar heads പുറത്തേക്ക് നിൽക്കുന്നു.",
        "Hydrophobic tails മധ്യഭാഗത്തേക്ക് ചേർന്ന് സുരക്ഷിതമായ ഒരു bilayer ഉണ്ടാക്കുന്നു.",
      ],
      takeaway: "This bilayer arrangement forms the basic structure of the plasma membrane.",
    },
  ],
  concept_visual: {
    type: "concept_map",
    title: "Structure & Function of Cell Membrane",
    nodes: [
      { id: "membrane", label_en: "Cell Membrane", label_ml: "കോശസ്തരം" },
      { id: "bilayer", label_en: "Lipid Bilayer", label_ml: "ലിപിഡ് ഇരട്ട പാളി" },
      { id: "heads", label_en: "Polar Heads (Outer)", label_ml: "പുറംഭാഗം" },
      { id: "tails", label_en: "Hydrophobic Tails (Inner)", label_ml: "ഉൾഭാഗം" },
      { id: "transport", label_en: "Selective Transport", label_ml: "തിരഞ്ഞെടുത്ത ഗതാഗതം" },
    ],
    edges: [
      { source: "membrane", target: "bilayer", label: "made of" },
      { source: "bilayer", target: "heads", label: "faces out" },
      { source: "bilayer", target: "tails", label: "faces in" },
      { source: "membrane", target: "transport", label: "controls" },
    ],
  },
  sources: MOCK_RETRIEVE.sources,
  grounded: true,
};

export const MOCK_QUIZ: QuizResponse = {
  topic: "Cell Membrane",
  questions: [
    {
      id: "q1",
      type: "mcq",
      question: "How are the lipids arranged in the cell membrane?",
      question_ml: "കോശസ്തരത്തിൽ ലിപിഡുകൾ എങ്ങനെയാണ് ക്രമീകരിച്ചിരിക്കുന്നത്?",
      options: ["Single layer", "Bilayer", "Circular ring", "Random clusters"],
      correct_index: 1,
      explanation_ml: "കോശസ്തരത്തിൽ ലിപിഡുകൾ ഇരട്ട പാളിയായി (bilayer) ആണ് ക്രമീകരിച്ചിരിക്കുന്നത്.",
    },
    {
      id: "q2",
      type: "mcq",
      question: "Which part of the membrane lipid faces the inner part?",
      question_ml: "ലിപിഡ് തന്മാത്രയുടെ ഏത് ഭാഗമാണ് ഉൾഭാഗത്തേക്ക് തിരിഞ്ഞിരിക്കുന്നത്?",
      options: ["Polar head", "Carbohydrate chain", "Hydrophobic tail", "Protein pore"],
      correct_index: 2,
      explanation_ml: "വെള്ളത്തെ അകറ്റുന്ന hydrophobic tails ഉള്ളിലേക്കാണ് തിരിഞ്ഞിരിക്കുന്നത്.",
    },
    {
      id: "q3",
      type: "short",
      question: "What does 'selectively permeable' mean for the plasma membrane?",
      question_ml: "പ്ലാസ്മാ സ്തരം 'selectively permeable' ആണെന്ന് പറയുന്നതിന്റെ അർത്ഥം എന്താണ്?",
      options: [],
      model_answer: "It allows only certain molecules present on either side to pass through it.",
      explanation_ml: "എല്ലാ തന്മാത്രകളെയും അല്ല, തിരഞ്ഞെടുത്ത ചില തന്മാത്രകളെ മാത്രം കടത്തിവിടുന്ന ഗുണമാണിത്.",
    },
  ],
  sources: MOCK_RETRIEVE.sources,
  grounded: true,
};

export function mockAdapt(scorePercent: number): AdaptResponse {
  if (scorePercent < 40) {
    return {
      score_percent: scorePercent,
      language_balance: "malayalam_heavy",
      learning_level: "beginner",
      extra_examples: true,
      rule: "Below 40%: more Malayalam, simpler explanations and additional examples.",
    };
  }
  if (scorePercent > 70) {
    return {
      score_percent: scorePercent,
      language_balance: "english_heavy",
      learning_level: "advanced",
      extra_examples: false,
      rule: "Above 70%: more English, keeping Malayalam support where needed.",
    };
  }
  return {
    score_percent: scorePercent,
    language_balance: "balanced",
    learning_level: "intermediate",
    extra_examples: false,
    rule: "40 to 70%: balanced Malayalam and English explanation.",
  };
}

export function mockEvaluate(
  topic: string,
  questions: QuizResponse["questions"],
  answers: Array<{ question_id: string; selected_index?: number | null; answer_text?: string | null }>,
): QuizEvaluateResponse {
  const answerMap = new Map(answers.map((a) => [a.question_id, a]));
  let totalScore = 0;
  let correctCount = 0;

  const results = questions.map((q) => {
    const ans = answerMap.get(q.id);
    if (q.type === "mcq") {
      const isCorrect = ans?.selected_index === q.correct_index;
      if (isCorrect) {
        correctCount += 1;
        totalScore += 1;
      }
      return {
        question_id: q.id,
        correct: isCorrect,
        score: isCorrect ? 1 : 0,
        feedback_ml: isCorrect ? `ശരിയാണ്! ${q.explanation_ml}` : `ശരിയല്ല. ${q.explanation_ml}`,
        correct_answer: q.correct_index !== null && q.correct_index !== undefined ? q.options[q.correct_index] : "",
      };
    }

    const text = (ans?.answer_text ?? "").trim().toLowerCase();
    const isCorrect = text.length >= 6 && (text.includes("some") || text.includes("certain") || text.includes("ചില") || text.includes("മാത്രം"));
    const score = isCorrect ? 1 : text.length > 0 ? 0.5 : 0;
    if (isCorrect) correctCount += 1;
    totalScore += score;
    return {
      question_id: q.id,
      correct: isCorrect,
      score,
      feedback_ml: isCorrect ? `നല്ല ഉത്തരം! ${q.explanation_ml}` : `മാതൃകാ ഉത്തരം ശ്രദ്ധിക്കൂ: ${q.explanation_ml}`,
      correct_answer: q.model_answer ?? "",
    };
  });

  const scorePercent = questions.length > 0 ? Math.round((totalScore / questions.length) * 100) : 0;
  return {
    topic,
    score_percent: scorePercent,
    correct_count: correctCount,
    total: questions.length,
    results,
    adaptation: mockAdapt(scorePercent),
  };
}

export const MOCK_OFFLINE_PACK: OfflinePack = {
  pack_version: 1,
  generated_at: new Date().toISOString(),
  topic: "Cell Membrane",
  language_balance: "balanced",
  learning_level: "beginner",
  explanation: MOCK_EXPLAIN,
  examples: MOCK_EXAMPLES,
  quiz: MOCK_QUIZ,
  sources: MOCK_RETRIEVE.sources,
};
