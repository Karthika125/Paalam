import { apiRequest, isMockModeEnabled, mockEnvelopeDelay } from "./client";
import type { SynthesizeRequest, SynthesizeResponse, TranscribeResponse } from "../types/api";

/**
 * Send raw audio bytes (NOT multipart) to POST /api/speech/transcribe.
 * Supported MIME types: audio/wav, audio/mp3, audio/aac, audio/ogg, audio/flac, audio/aiff.
 * Browser MediaRecorder webm/mp4 outputs are rejected with 415 — encode to WAV first.
 */
export async function transcribeAudio(audioBlob: Blob, mimeType = "audio/wav"): Promise<TranscribeResponse> {
  if (isMockModeEnabled()) {
    return mockEnvelopeDelay({
      text: "What is the function of the cell membrane?",
      language: "ml-IN",
    });
  }

  return apiRequest<TranscribeResponse>("/api/speech/transcribe", {
    method: "POST",
    headers: {
      "Content-Type": mimeType,
    },
    body: audioBlob,
  });
}

export async function synthesizeSpeech(req: SynthesizeRequest): Promise<SynthesizeResponse> {
  if (isMockModeEnabled()) {
    // Return a tiny valid silent WAV (100ms @ 8kHz mono) in mock mode so playback doesn't error.
    return mockEnvelopeDelay({
      audio_base64: createSilentWavBase64(0.15, 8000),
      mime_type: "audio/wav",
      sample_rate: 8000,
    });
  }

  return apiRequest<SynthesizeResponse>("/api/speech/synthesize", {
    method: "POST",
    body: {
      text: req.text.slice(0, 2000),
      ...(req.voice ? { voice: req.voice } : {}),
    },
  });
}

function createSilentWavBase64(durationSec: number, sampleRate: number): string {
  const numSamples = Math.floor(durationSec * sampleRate);
  const buffer = new ArrayBuffer(44 + numSamples * 2);
  const view = new DataView(buffer);
  const writeString = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };
  writeString(0, "RIFF");
  view.setUint32(4, 36 + numSamples * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(36, "data");
  view.setUint32(40, numSamples * 2, true);

  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}
