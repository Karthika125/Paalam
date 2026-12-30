import { openDB, type DBSchema, type IDBPDatabase } from "idb";
import type {
  ChapterStatus,
  LanguageBalance,
  LearningLevel,
  OfflinePack,
  SynthesizeResponse,
} from "../types/api";

export interface SavedChapterEntry {
  chapter_id: string;
  title?: string | null;
  status: ChapterStatus;
  total_pages: number;
  updated_at: string;
}

export interface StoredOfflinePack {
  id: string;
  chapter_id: string;
  pack: OfflinePack;
  audio?: SynthesizeResponse | null;
  saved_at: string;
}

export interface LearningProfile {
  language_balance: LanguageBalance;
  learning_level: LearningLevel;
  last_score_percent?: number | null;
  last_rule?: string | null;
}

interface PaalamDB extends DBSchema {
  chapters: {
    key: string;
    value: SavedChapterEntry;
  };
  offlinePacks: {
    key: string;
    value: StoredOfflinePack;
  };
  settings: {
    key: string;
    value: LearningProfile;
  };
}

let dbPromise: Promise<IDBPDatabase<PaalamDB>> | null = null;

function getDb(): Promise<IDBPDatabase<PaalamDB>> {
  if (!dbPromise) {
    dbPromise = openDB<PaalamDB>("paalam-local", 1, {
      upgrade(db) {
        if (!db.objectStoreNames.contains("chapters")) {
          db.createObjectStore("chapters", { keyPath: "chapter_id" });
        }
        if (!db.objectStoreNames.contains("offlinePacks")) {
          db.createObjectStore("offlinePacks", { keyPath: "id" });
        }
        if (!db.objectStoreNames.contains("settings")) {
          db.createObjectStore("settings");
        }
      },
    });
  }
  return dbPromise;
}

// --- Chapters index (since backend has no GET /api/textbook list route) ----

export async function listSavedChapters(): Promise<SavedChapterEntry[]> {
  const db = await getDb();
  const entries = await db.getAll("chapters");
  return entries.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

export async function saveChapterEntry(entry: SavedChapterEntry): Promise<void> {
  const db = await getDb();
  await db.put("chapters", entry);
}

export async function removeChapterEntry(chapter_id: string): Promise<void> {
  const db = await getDb();
  await db.delete("chapters", chapter_id);
}

// --- Offline lesson packs + optional cached TTS audio ----------------------

export async function listOfflinePacks(): Promise<StoredOfflinePack[]> {
  const db = await getDb();
  const packs = await db.getAll("offlinePacks");
  return packs.sort((a, b) => b.saved_at.localeCompare(a.saved_at));
}

export async function saveOfflinePack(entry: StoredOfflinePack): Promise<void> {
  const db = await getDb();
  await db.put("offlinePacks", entry);
}

export async function deleteOfflinePack(id: string): Promise<void> {
  const db = await getDb();
  await db.delete("offlinePacks", id);
}

export async function clearOfflineData(): Promise<void> {
  const db = await getDb();
  await db.clear("offlinePacks");
  await db.clear("chapters");
}

// --- Adaptive learning profile ---------------------------------------------

export const DEFAULT_LEARNING_PROFILE: LearningProfile = {
  language_balance: "balanced",
  learning_level: "beginner",
  last_score_percent: null,
  last_rule: null,
};

export async function loadLearningProfile(): Promise<LearningProfile> {
  try {
    const db = await getDb();
    const saved = await db.get("settings", "profile");
    return saved ?? DEFAULT_LEARNING_PROFILE;
  } catch {
    return DEFAULT_LEARNING_PROFILE;
  }
}

export async function saveLearningProfile(profile: LearningProfile): Promise<void> {
  try {
    const db = await getDb();
    await db.put("settings", profile, "profile");
  } catch {
    // Ignore storage quota errors
  }
}
