import { CheckCircle2, Loader2, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { API_BASE_URL, checkHealth } from "../api";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import type { LearningProfile } from "../lib/db";
import { LANGUAGE_BALANCE_LABELS, LEARNING_LEVEL_LABELS } from "../lib/labels";
import type { LanguageBalance, LearningLevel } from "../types/api";

interface SettingsPageProps {
  profile: LearningProfile;
  mockMode: boolean;
  onUpdateProfile: (profile: LearningProfile) => Promise<void>;
  onToggleMockMode: (enabled: boolean) => void;
  onClearOfflineData: () => Promise<void>;
}

export function SettingsPage({
  profile,
  mockMode,
  onUpdateProfile,
  onToggleMockMode,
  onClearOfflineData,
}: SettingsPageProps) {
  const [checking, setChecking] = useState(false);
  const [healthStatus, setHealthStatus] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [clearedMsg, setClearedMsg] = useState<string | null>(null);
  // Developer tools (API endpoint, health ping, Mock Mode) are hidden on the live site.
  // They show in local development, with ?dev=1 in the URL (a presenter's backup switch
  // to demo fixtures), or while Mock Mode is on so it can always be turned off again.
  const showDevTools =
    import.meta.env.DEV || new URLSearchParams(window.location.search).has("dev") || mockMode;

  const handleHealthCheck = async () => {
    setError(null);
    setHealthStatus(null);
    setChecking(true);
    try {
      const res = await checkHealth();
      setHealthStatus(`${res.service} · ${res.status}`);
    } catch (err) {
      setError(err);
    } finally {
      setChecking(false);
    }
  };

  const handleClear = async () => {
    setClearedMsg(null);
    await onClearOfflineData();
    setClearedMsg("Saved chapters and lessons on this device were cleared.");
  };

  return (
    <div className="mx-auto max-w-3xl space-y-7 pt-2 sm:pt-4">
      <div className="animate-rise text-center">
        <h1 className="font-display text-3xl font-semibold text-ink sm:text-4xl">
          Controls
        </h1>
      </div>

      {/* Language Balance Spectrum Selector */}
      <section className="surface-porcelain animate-rise-delay-1 space-y-5 rounded-[2rem] p-6 sm:p-8">
        <div>
          <h2 className="font-display text-2xl text-ink">Language Balance</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Automatically adapts after each quiz, or override it here anytime.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {(Object.keys(LANGUAGE_BALANCE_LABELS) as LanguageBalance[]).map((bal) => {
            const active = profile.language_balance === bal;
            const meta = LANGUAGE_BALANCE_LABELS[bal];
            return (
              <button
                key={bal}
                type="button"
                onClick={() => onUpdateProfile({ ...profile, language_balance: bal })}
                className={`rounded-[1.5rem] p-5 text-left transition ${
                  active
                    ? "surface-obsidian text-porcelain"
                    : "border border-hairline bg-canvas/60 text-ink hover:border-jade/40"
                }`}
              >
                <p className="font-display text-2xl">{meta.en}</p>
                <p className={`font-ml text-xs ${active ? "text-[#7fd1bc]" : "text-jade"}`}>
                  {meta.ml}
                </p>
                <p className={`mt-2 text-xs leading-relaxed ${active ? "text-porcelain/85" : "text-ink-muted"}`}>
                  {meta.desc}
                </p>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-hairline pt-4">
          <span className="font-mono-meta mr-2 text-[10px] tracking-[0.16em] text-ink-subtle uppercase">
            Complexity
          </span>
          {(Object.keys(LEARNING_LEVEL_LABELS) as LearningLevel[]).map((lvl) => {
            const active = profile.learning_level === lvl;
            return (
              <button
                key={lvl}
                type="button"
                onClick={() => onUpdateProfile({ ...profile, learning_level: lvl })}
                className={`rounded-full px-4 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-obsidian text-porcelain"
                    : "border border-hairline-strong bg-transparent text-ink-muted hover:text-ink"
                }`}
              >
                {LEARNING_LEVEL_LABELS[lvl]}
              </button>
            );
          })}
        </div>
      </section>

      {/* Backend connection ledger (developer tools) */}
      {showDevTools && (
      <section className="surface-porcelain animate-rise-delay-2 divide-y divide-hairline rounded-[2rem] p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-5">
          <div>
            <h2 className="font-display text-2xl text-ink">API Endpoint</h2>
            <p className="font-mono-meta mt-1 text-xs text-ink-subtle">
              {API_BASE_URL ||
                (import.meta.env.DEV
                  ? "Same-origin proxy (/api → localhost:8000)"
                  : "Same-origin /api (forwarded to the Paalam API)")}
            </p>
          </div>
          <div className="flex items-center gap-3">
            {healthStatus && (
              <span className="font-mono-meta inline-flex items-center gap-1.5 text-[11px] text-jade">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                {healthStatus}
              </span>
            )}
            <button
              type="button"
              onClick={handleHealthCheck}
              disabled={checking}
              className="inline-flex items-center gap-1.5 rounded-full bg-obsidian px-4 py-2 text-xs font-medium text-porcelain transition hover:bg-jade disabled:opacity-50"
            >
              {checking ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Ping /api/health
            </button>
          </div>
        </div>

        {error ? (
          <div className="py-4">
            <ErrorAlert error={error} onDismiss={() => setError(null)} />
          </div>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-4 py-5">
          <div>
            <p className="text-sm font-semibold text-ink">Demo Fixtures (Mock Mode)</p>
            <p className="text-xs text-ink-muted">
              Simulate envelope responses locally without FastAPI or Gemini.
            </p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={mockMode}
            onClick={() => onToggleMockMode(!mockMode)}
            className={`relative h-7 w-12 rounded-full transition ${
              mockMode ? "bg-brass" : "bg-ink/15"
            }`}
          >
            <span
              className={`absolute top-1 left-1 h-5 w-5 rounded-full bg-porcelain shadow-xs transition ${
                mockMode ? "translate-x-5" : "translate-x-0"
              }`}
            />
          </button>
        </div>
      </section>
      )}

      <section className="surface-porcelain animate-rise-delay-2 rounded-[2rem] p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-ink">Reset this device</p>
            <p className="text-xs text-ink-muted">
              Removes saved chapters and Vault lessons from this browser. Uploaded textbook pages stay on the server.
            </p>
            {clearedMsg && (
              <p className="font-mono-meta mt-1 text-[11px] text-jade">{clearedMsg}</p>
            )}
          </div>
          <button
            type="button"
            onClick={handleClear}
            className="inline-flex items-center gap-1.5 rounded-full border border-crimson/25 bg-crimson-soft px-4 py-2 text-xs font-medium text-crimson transition hover:bg-crimson hover:text-porcelain"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Reset
          </button>
        </div>
      </section>
    </div>
  );
}
