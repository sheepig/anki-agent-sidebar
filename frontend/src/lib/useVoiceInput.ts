import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { sendToPython } from "@/lib/bridge";
import type { AudioAttachment } from "@/lib/types";
import {
  canUseWebVoiceRecorder,
  startWebVoiceRecording,
  type VoiceRecorderSession,
} from "@/lib/voiceRecorder";

export function useVoiceInput() {
  const [isRecording, setIsRecording] = useState(false);
  const [recordingMs, setRecordingMs] = useState(0);
  const [pendingAudio, setPendingAudio] = useState<AudioAttachment | null>(null);
  const [recordError, setRecordError] = useState("");

  const webSessionRef = useRef<VoiceRecorderSession | null>(null);
  const usingNativeRef = useRef(false);
  const startedAtRef = useRef(0);
  const timerRef = useRef<number | null>(null);

  const stopTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const startTimer = useCallback(() => {
    stopTimer();
    startedAtRef.current = Date.now();
    setRecordingMs(0);
    timerRef.current = window.setInterval(() => {
      setRecordingMs(Date.now() - startedAtRef.current);
    }, 200);
  }, [stopTimer]);

  useEffect(() => {
    return () => {
      stopTimer();
      webSessionRef.current?.cancel();
      webSessionRef.current = null;
      if (usingNativeRef.current) {
        sendToPython({ action: "cancel_audio_record" });
        usingNativeRef.current = false;
      }
    };
  }, [stopTimer]);

  const startRecording = useCallback(async () => {
    setRecordError("");
    if (canUseWebVoiceRecorder()) {
      try {
        const session = await startWebVoiceRecording();
        webSessionRef.current = session;
        usingNativeRef.current = false;
        setIsRecording(true);
        startTimer();
        return;
      } catch {
        // Fallback to Anki native recorder via Python bridge.
      }
    }
    usingNativeRef.current = true;
    setIsRecording(true);
    startTimer();
    sendToPython({ action: "start_audio_record" });
  }, [startTimer]);

  const stopRecording = useCallback(async () => {
    stopTimer();
    if (webSessionRef.current) {
      const session = webSessionRef.current;
      webSessionRef.current = null;
      setIsRecording(false);
      try {
        const clip = await session.stop();
        setPendingAudio(clip);
      } catch (err) {
        setRecordError(err instanceof Error ? err.message : String(err));
      }
      return;
    }
    if (usingNativeRef.current) {
      sendToPython({ action: "stop_audio_record" });
    } else {
      setIsRecording(false);
    }
  }, [stopTimer]);

  const cancelRecording = useCallback(() => {
    stopTimer();
    if (webSessionRef.current) {
      webSessionRef.current.cancel();
      webSessionRef.current = null;
    }
    if (usingNativeRef.current) {
      usingNativeRef.current = false;
      sendToPython({ action: "cancel_audio_record" });
    }
    setIsRecording(false);
    setRecordingMs(0);
  }, [stopTimer]);

  const handleNativeRecordState = useCallback(
    (payload: Record<string, unknown>) => {
      const recording = Boolean(payload.recording);
      const err = typeof payload.error === "string" ? payload.error : "";
      if (!recording) {
        stopTimer();
        usingNativeRef.current = false;
        setIsRecording(false);
      }
      if (err) {
        setRecordError(err);
      }
    },
    [stopTimer],
  );

  const handleNativeRecorded = useCallback((payload: Record<string, unknown>) => {
    const data = typeof payload.data === "string" ? payload.data : "";
    if (!data) return;
    setPendingAudio({
      data,
      mimeType: typeof payload.mimeType === "string" ? payload.mimeType : "audio/wav",
      durationMs: typeof payload.durationMs === "number" ? payload.durationMs : 0,
    });
  }, []);

  const clearPendingAudio = useCallback(() => {
    setPendingAudio(null);
    setRecordError("");
  }, []);

  return {
    isRecording,
    recordingMs,
    pendingAudio,
    recordError,
    startRecording,
    stopRecording,
    cancelRecording,
    clearPendingAudio,
    handleNativeRecordState,
    handleNativeRecorded,
  };
}
