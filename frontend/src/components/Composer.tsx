import { MessageSquarePlus, Mic, Send, Square, X } from "lucide-preact";
import type { JSX, RefObject } from "preact";
import { InlineBase64AudioPlayer } from "@/components/AudioClipCard";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { AudioAttachment, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";
import { formatDurationMs } from "@/lib/voiceRecorder";

export interface ComposerProps {
  value: string;
  isStreaming: boolean;
  audioInputSupported: boolean;
  audioCapabilityChecked: boolean;
  isRecording: boolean;
  recordingMs: number;
  pendingAudio: AudioAttachment | null;
  recordError: string;
  inputRef: RefObject<HTMLTextAreaElement>;
  t: TranslateFn;
  onChange: (value: string) => void;
  onSend: () => void;
  onCancel: () => void;
  onReset: () => void;
  onStartVoice: () => void;
  onStopVoice: () => void;
  onCancelVoice: () => void;
  onClearAudio: () => void;
}

export function Composer({
  value,
  isStreaming,
  audioInputSupported,
  audioCapabilityChecked,
  isRecording,
  recordingMs,
  pendingAudio,
  recordError,
  inputRef,
  t,
  onChange,
  onSend,
  onCancel,
  onReset,
  onStartVoice,
  onStopVoice,
  onCancelVoice,
  onClearAudio,
}: ComposerProps) {
  const newChatTitle = t("newChatTip", "Start a new chat");
  const hasInput = Boolean(value.trim() || pendingAudio);
  const voiceTitle = isRecording
    ? t("voiceStopTip", "Stop recording")
    : audioInputSupported
      ? t("voiceInputTip", "Record voice message (ACP audio)")
      : audioCapabilityChecked
        ? t(
            "voiceUnsupportedTip",
            "Voice input unavailable — active ACP agent/model does not support audio input",
          )
        : t("voiceCheckingTip", "Connect an audio-capable ACP agent to enable voice input");

  return (
    <footer class="flex shrink-0 flex-col gap-1.5 border-t border-border bg-card px-2.5 py-2">
      {isRecording ? (
        <div
          id="voice-recording-bar"
          class="flex items-center justify-between gap-2 rounded-md border border-destructive-border bg-destructive-soft px-2 py-1 text-xs text-destructive"
        >
          <div class="flex items-center gap-1.5">
            <span class="h-2 w-2 animate-pulse rounded-full bg-destructive" aria-hidden="true" />
            <span class="font-medium">{t("voiceRecordingStatus", "Recording...")}</span>
            <span class="font-mono text-[11px]">{formatDurationMs(recordingMs)}</span>
          </div>
          <div class="flex items-center gap-1">
            <Button
              id="btn-voice-stop"
              size="xs"
              variant="destructive"
              onClick={onStopVoice}
            >
              <Square class="h-2.5 w-2.5" aria-hidden="true" />
              <span>{t("stopBtn", "Stop")}</span>
            </Button>
            <Button
              id="btn-voice-cancel"
              size="iconSm"
              variant="ghost"
              title={t("voiceCancelTip", "Discard recording")}
              aria-label={t("voiceCancelTip", "Discard recording")}
              onClick={onCancelVoice}
            >
              <X class="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      ) : pendingAudio ? (
        <div id="voice-attachment-preview" class="flex items-center gap-1.5">
          <div class="min-w-0 flex-1">
            <InlineBase64AudioPlayer
              data={pendingAudio.data}
              mimeType={pendingAudio.mimeType}
              durationMs={pendingAudio.durationMs}
              label={t("voiceMessageLabel", "Voice message")}
              compact
              t={t}
            />
          </div>
          <Button
            id="btn-voice-clear"
            size="iconSm"
            variant="ghost"
            title={t("voiceRemoveTip", "Remove voice clip")}
            aria-label={t("voiceRemoveTip", "Remove voice clip")}
            onClick={onClearAudio}
          >
            <X class="h-3.5 w-3.5" />
          </Button>
        </div>
      ) : null}

      {recordError ? (
        <div class="text-[11px] text-destructive">{recordError}</div>
      ) : null}

      <Textarea
        id="prompt-input"
        textareaRef={inputRef}
        rows={2}
        value={value}
        placeholder={t("promptPlaceholder", "Ask the active ACP agent about this card...")}
        class="max-h-36 min-h-[48px] resize-y bg-background"
        onInput={(e: JSX.TargetedEvent<HTMLTextAreaElement, Event>) => onChange(e.currentTarget.value)}
        onKeyDown={(e: KeyboardEvent) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
            e.preventDefault();
            onSend();
          }
        }}
      />

      <div class="flex items-center justify-between gap-2">
        <Button
          id="btn-reset"
          variant="ghost"
          size="sm"
          title={newChatTitle}
          aria-label={newChatTitle}
          onClick={onReset}
        >
          <MessageSquarePlus class="h-3.5 w-3.5" aria-hidden="true" />
          <span>{t("newChatBtn", "New Chat")}</span>
        </Button>

        <div class="flex items-center gap-1.5">
          <Button
            id="btn-voice"
            variant={isRecording ? "destructive" : "ghost"}
            size="iconSm"
            disabled={!audioInputSupported && !isRecording}
            data-audio-supported={audioInputSupported ? "1" : "0"}
            title={voiceTitle}
            aria-label={voiceTitle}
            class={cn(
              "h-7 w-7",
              !audioInputSupported && !isRecording && "opacity-45",
            )}
            onClick={() => (isRecording ? onStopVoice() : onStartVoice())}
          >
            {isRecording ? (
              <Square class="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <Mic class="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </Button>
          <Button
            id="btn-cancel"
            variant="destructive"
            size="sm"
            hidden={!isStreaming}
            onClick={onCancel}
          >
            {t("stopBtn", "Stop")}
          </Button>
          <Button
            id="btn-send"
            variant="default"
            size="sm"
            disabled={!hasInput}
            onClick={onSend}
          >
            <Send class="h-3 w-3" aria-hidden="true" />
            <span id="btn-send-label">{t("sendBtn", "Send")}</span>
          </Button>
        </div>
      </div>
    </footer>
  );
}
