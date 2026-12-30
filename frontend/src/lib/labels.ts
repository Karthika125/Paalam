import type { LanguageBalance, LearningLevel } from "../types/api";

export const LANGUAGE_BALANCE_LABELS: Record<LanguageBalance, { en: string; ml: string; desc: string }> = {
  malayalam_heavy: {
    en: "More Malayalam",
    ml: "മലയാളം കൂടുതൽ",
    desc: "Simpler explanations led in Malayalam with English key terms.",
  },
  balanced: {
    en: "Balanced",
    ml: "സമതുലിതം",
    desc: "Even blend of Malayalam explanations and English scientific terms.",
  },
  english_heavy: {
    en: "More English",
    ml: "ഇംഗ്ലീഷ് കൂടുതൽ",
    desc: "English-first explanations with Malayalam support where needed.",
  },
};

export const LEARNING_LEVEL_LABELS: Record<LearningLevel, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
};
