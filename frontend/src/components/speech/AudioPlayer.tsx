import { Loader2, Pause, Volume2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { synthesizeSpeech } from "../../api";
import { base64ToAudioObjectUrl } from "../../lib/audio";
import type { SynthesizeResponse } from "../../types/api";
import { ErrorAlert } from "../ui/ErrorAlert";

interface AudioPlayerProps {
  text: string;
  cachedAudio?: SynthesizeResponse | null;
  label?: string;
}

export function AudioPlayer({
  text,
  cachedAudio,
  label = "Listen",
}: AudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      audioRef.current?.pause();
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
    };
  }, []);

  const handleToggle = async () => {
    setError(null);

    if (playing && audioRef.current) {
      audioRef.current.pause();
      setPlaying(false);
      return;
    }

    if (audioRef.current && objectUrlRef.current) {
      try {
        await audioRef.current.play();
        setPlaying(true);
        return;
      } catch {
        // Fall through to reload audio
      }
    }

    setLoading(true);
    try {
      const synth = cachedAudio ?? (await synthesizeSpeech({ text }));
      // The student left this view while speech was being generated: do not start playback.
      if (!mountedRef.current) return;
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
      const url = base64ToAudioObjectUrl(synth.audio_base64, synth.mime_type);
      objectUrlRef.current = url;

      const audio = new Audio(url);
      audio.onended = () => setPlaying(false);
      audio.onerror = () => {
        setPlaying(false);
        setError("Could not play generated audio.");
      };
      audioRef.current = audio;
      await audio.play();
      if (!mountedRef.current) {
        audio.pause();
        return;
      }
      setPlaying(true);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={handleToggle}
        disabled={loading || !text.trim()}
        className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-medium transition ${
          playing
            ? "bg-brass text-porcelain shadow-xs hover:bg-brass/90"
            : "bg-obsidian text-porcelain hover:bg-jade"
        } disabled:cursor-not-allowed disabled:opacity-50`}
      >
        {loading ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        ) : playing ? (
          <Pause className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>{loading ? "Synthesizing..." : playing ? "Pause audio" : label}</span>
      </button>
      {error ? <ErrorAlert error={error} onDismiss={() => setError(null)} /> : null}
    </div>
  );
}
