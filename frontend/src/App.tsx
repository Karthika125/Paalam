import {
  ArrowUpRight,
  BookOpen,
  Camera,
  CloudOff,
  SlidersHorizontal,
  Sparkles,
  WifiOff,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { isMockModeEnabled, setMockModeOverride } from "./api";
import { PaalamLogo } from "./components/ui/PaalamLogo";
import { useOnlineStatus } from "./hooks/useOnlineStatus";
import {
  clearOfflineData,
  DEFAULT_LEARNING_PROFILE,
  deleteOfflinePack,
  listOfflinePacks,
  listSavedChapters,
  loadLearningProfile,
  removeChapterEntry,
  saveChapterEntry,
  saveLearningProfile,
  saveOfflinePack,
  type LearningProfile,
  type SavedChapterEntry,
  type StoredOfflinePack,
} from "./lib/db";
import { LibraryPage } from "./pages/LibraryPage";
import { OfflinePage } from "./pages/OfflinePage";
import { ScanPage } from "./pages/ScanPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StudyPage } from "./pages/StudyPage";
import type { AdaptResponse } from "./types/api";

export type AppTab = "scan" | "study" | "library" | "offline" | "settings";

const NAV_ITEMS: Array<{ id: AppTab; label: string; icon: typeof Camera }> = [
  { id: "scan", label: "Scan", icon: Camera },
  { id: "study", label: "Study", icon: Sparkles },
  { id: "library", label: "Library", icon: BookOpen },
  { id: "offline", label: "Vault", icon: CloudOff },
  { id: "settings", label: "Controls", icon: SlidersHorizontal },
];

function readHashTab(): AppTab {
  const raw = window.location.hash.replace(/^#/, "");
  if (NAV_ITEMS.some((item) => item.id === raw)) {
    return raw as AppTab;
  }
  return "scan";
}

export function App() {
  const isOnline = useOnlineStatus();
  const [tab, setTab] = useState<AppTab>(() => readHashTab());
  const [studyChapterId, setStudyChapterId] = useState<string | null>(null);
  const [mockMode, setMockMode] = useState<boolean>(() => isMockModeEnabled());
  const [profile, setProfile] = useState<LearningProfile>(DEFAULT_LEARNING_PROFILE);
  const [chapters, setChapters] = useState<SavedChapterEntry[]>([]);
  const [offlinePacks, setOfflinePacks] = useState<StoredOfflinePack[]>([]);

  // Set once the student changes the profile, so the initial load does not overwrite it.
  const profileChangedRef = useRef(false);

  useEffect(() => {
    // Each store loads on its own: if IndexedDB fails for one, the others still load.
    void loadLearningProfile()
      .then((loaded) => {
        if (!profileChangedRef.current) setProfile(loaded);
      })
      .catch(() => undefined);
    void listSavedChapters()
      .then(setChapters)
      .catch(() => undefined);
    void listOfflinePacks()
      .then(setOfflinePacks)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const onHashChange = () => setTab(readHashTab());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = useCallback((nextTab: AppTab, chapterId?: string) => {
    if (chapterId) setStudyChapterId(chapterId);
    setTab(nextTab);
    window.location.hash = nextTab;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handleSaveChapter = useCallback(async (entry: SavedChapterEntry) => {
    await saveChapterEntry(entry);
    setChapters(await listSavedChapters());
  }, []);

  const handleRemoveChapter = useCallback(async (chapterId: string) => {
    await removeChapterEntry(chapterId);
    setChapters(await listSavedChapters());
  }, []);

  const handleSavePack = useCallback(async (entry: StoredOfflinePack) => {
    await saveOfflinePack(entry);
    setOfflinePacks(await listOfflinePacks());
  }, []);

  const handleDeletePack = useCallback(async (id: string) => {
    await deleteOfflinePack(id);
    setOfflinePacks(await listOfflinePacks());
  }, []);

  const handleUpdateProfile = useCallback(async (next: LearningProfile) => {
    profileChangedRef.current = true;
    setProfile(next);
    await saveLearningProfile(next);
  }, []);

  const handleAdapted = useCallback(
    (adaptation: AdaptResponse) => {
      const next: LearningProfile = {
        language_balance: adaptation.language_balance,
        learning_level: adaptation.learning_level,
        last_score_percent: adaptation.score_percent,
        last_rule: adaptation.rule,
      };
      void handleUpdateProfile(next);
    },
    [handleUpdateProfile],
  );

  const handleToggleMockMode = useCallback((enabled: boolean) => {
    setMockModeOverride(enabled);
    setMockMode(enabled);
  }, []);

  const handleClearOfflineData = useCallback(async () => {
    await clearOfflineData();
    setChapters([]);
    setOfflinePacks([]);
  }, []);

  return (
    <div className="min-h-dvh text-ink">
      {/* Minimal editorial masthead */}
      <header className="mx-auto max-w-6xl px-5 pt-6 pb-4 sm:px-8 sm:pt-8">
        <div className="flex items-center justify-between gap-4 border-b border-hairline pb-4">
          <button
            type="button"
            onClick={() => navigate("scan")}
            className="group flex items-center gap-3 text-left"
          >
            <PaalamLogo size={32} className="transition-transform duration-200 group-hover:scale-105" />
            <div className="flex items-baseline gap-2">
              <span className="font-display text-xl font-semibold tracking-tight text-ink sm:text-[23px]">
                Paalam
              </span>
              <span className="font-ml text-xs font-semibold text-jade">
                പാലം
              </span>
            </div>
          </button>

          <div className="flex items-center gap-2.5">
            {!isOnline ? (
              <span className="font-mono-meta inline-flex items-center gap-1.5 rounded-full border border-ochre/25 bg-ochre-soft px-3 py-1 text-[10px] font-medium tracking-wider text-ochre uppercase">
                <WifiOff className="h-3 w-3" aria-hidden="true" />
                Offline
              </span>
            ) : mockMode ? (
              <button
                type="button"
                onClick={() => navigate("settings")}
                className="font-mono-meta inline-flex items-center gap-1.5 rounded-full border border-brass/30 bg-brass-soft px-3 py-1 text-[10px] font-medium tracking-wider text-brass uppercase transition hover:border-brass/60"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-brass" aria-hidden="true" />
                Demo Fixtures
              </button>
            ) : null}

            {tab !== "study" && (
              <button
                type="button"
                onClick={() => navigate("study")}
                className="hidden items-center gap-1 rounded-full bg-obsidian px-3.5 py-1.5 text-xs font-medium text-porcelain transition hover:bg-jade sm:inline-flex"
              >
                Ask
                <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Main editorial canvas */}
      <main className="mx-auto max-w-6xl px-5 pt-4 pb-32 sm:px-8 sm:pt-6">
        {tab === "scan" && (
          <ScanPage
            profile={profile}
            onSaveChapter={handleSaveChapter}
            onOpenStudy={(id) => navigate("study", id)}
            onOpenLibrary={() => navigate("library")}
          />
        )}
        {tab === "study" && (
          <StudyPage
            chapters={chapters}
            initialChapterId={studyChapterId}
            profile={profile}
            isOnline={isOnline}
            onAdapted={handleAdapted}
            onSavePack={handleSavePack}
          />
        )}
        {tab === "library" && (
          <LibraryPage
            chapters={chapters}
            onSaveChapter={handleSaveChapter}
            onRemoveChapter={handleRemoveChapter}
            onStudyChapter={(id) => navigate("study", id)}
          />
        )}
        {tab === "offline" && (
          <OfflinePage
            packs={offlinePacks}
            isOnline={isOnline}
            onDeletePack={handleDeletePack}
            onAdapted={handleAdapted}
          />
        )}
        {tab === "settings" && (
          <SettingsPage
            profile={profile}
            mockMode={mockMode}
            onUpdateProfile={handleUpdateProfile}
            onToggleMockMode={handleToggleMockMode}
            onClearOfflineData={handleClearOfflineData}
          />
        )}
      </main>

      {/* Floating frosted-obsidian dock (desktop & mobile) */}
      <div className="pointer-events-none fixed right-0 bottom-5 left-0 z-30 flex justify-center px-4">
        <nav
          aria-label="Primary navigation"
          className="dock-glass pointer-events-auto flex items-center gap-1 rounded-full p-1.5"
        >
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => navigate(id)}
                aria-current={active ? "page" : undefined}
                className={`group relative flex items-center gap-2 rounded-full px-3.5 py-2.5 text-xs font-medium transition-all duration-200 sm:px-4 ${
                  active
                    ? "bg-porcelain text-obsidian shadow-sm"
                    : "text-porcelain/85 hover:bg-white/12 hover:text-porcelain"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className={active ? "inline" : "hidden sm:inline"}>{label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </div>
  );
}

export default App;
