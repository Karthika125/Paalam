import { useCallback, useRef, useState } from "react";
import { transcribeAudio } from "../api";
import { WavRecorder } from "../lib/audio";

export type VoiceState = "idle" | "recording" | "transcribing";

export function useVoiceRecorder(onTranscript: (text: string) => void) {
  const recorderRef = useRef<WavRecorder | null>(null);
  const [state, setState] = useState<VoiceState>("idle");
  const [error, setError] = useState<string | null>(null);

  const toggleRecording = useCallback(async () => {
    setError(null);

    if (state === "transcribing") return;

    if (state === "idle") {
      try {
        const recorder = new WavRecorder();
        await recorder.start();
        recorderRef.current = recorder;
        setState("recording");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not access microphone.");
        setState("idle");
      }
      return;
    }

    if (state === "recording" && recorderRef.current) {
      setState("transcribing");
      try {
        const wavBlob = await recorderRef.current.stop();
        recorderRef.current = null;
        if (wavBlob.size < 200) {
          setError("Recording was too short. Please try again.");
          return;
        }
        const res = await transcribeAudio(wavBlob, "audio/wav");
        if (res.text.trim()) {
          onTranscript(res.text.trim());
        } else {
          setError("No speech detected. Please speak clearly and try again.");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Voice transcription failed.");
      } finally {
        setState("idle");
      }
    }
  }, [state, onTranscript]);

  const cancel = useCallback(() => {
    recorderRef.current?.cancel();
    recorderRef.current = null;
    setState("idle");
    setError(null);
  }, []);

  return { state, error, toggleRecording, cancel, clearError: () => setError(null) };
}
