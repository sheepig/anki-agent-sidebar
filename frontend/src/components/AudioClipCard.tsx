import { ChevronRight, Headphones, Pause, Play, Square, Volume2 } from "lucide-preact";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { AudioClipItem, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";
import { formatDurationMs } from "@/lib/voiceRecorder";

const SPEED_OPTIONS = [0.8, 1.0, 1.2] as const;

export function InlineBase64AudioPlayer({
  data,
  mimeType,
  durationMs,
  label,
  compact = false,
  t,
}: {
  data: string;
  mimeType: string;
  durationMs?: number;
  label?: string;
  compact?: boolean;
  t: TranslateFn;
}) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const [measuredMs, setMeasuredMs] = useState(durationMs || 0);
  const [speed, setSpeed] = useState<number>(1.0);

  const src = useMemo(
    () => `data:${mimeType || "audio/wav"};base64,${data}`,
    [data, mimeType],
  );

  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    el.playbackRate = speed;
  }, [speed]);

  const togglePlay = () => {
    const el = audioRef.current;
    if (!el) return;
    if (playing) {
      el.pause();
      setPlaying(false);
    } else {
      el.playbackRate = speed;
      el.play()
        .then(() => setPlaying(true))
        .catch(() => setPlaying(false));
    }
  };

  const cycleSpeed = () => {
    const idx = SPEED_OPTIONS.indexOf(speed as (typeof SPEED_OPTIONS)[number]);
    const next = SPEED_OPTIONS[(idx + 1) % SPEED_OPTIONS.length];
    setSpeed(next);
  };

  return (
    <div
      class={cn(
        "sidebar-audio-inline flex items-center gap-2 rounded-md border border-border/80 bg-muted/65 px-2 py-1 text-xs",
        compact ? "min-w-[168px]" : "w-full",
      )}
    >
      <audio
        ref={audioRef}
        src={src}
        preload="metadata"
        onLoadedMetadata={(e) => {
          const d = e.currentTarget.duration;
          if (Number.isFinite(d) && d > 0) setMeasuredMs(Math.round(d * 1000));
        }}
        onTimeUpdate={(e) => {
          const el = e.currentTarget;
          if (el.duration && Number.isFinite(el.duration)) {
            setProgress(Math.min(100, (el.currentTime / el.duration) * 100));
          }
        }}
        onEnded={() => {
          setPlaying(false);
          setProgress(0);
        }}
        onPause={() => setPlaying(false)}
      />

      <button
        type="button"
        onClick={togglePlay}
        aria-label={playing ? t("stopAudioBtn", "Stop") : t("playAudioBtn", "Play")}
        class="flex h-6 w-6 shrink-0 cursor-pointer items-center justify-center rounded-full bg-primary text-primary-foreground transition-colors hover:bg-primary-hover"
      >
        {playing ? <Pause class="h-3 w-3" /> : <Play class="ml-0.5 h-3 w-3" />}
      </button>

      <div class="flex min-w-0 flex-1 flex-col gap-1">
        {label ? (
          <span class="truncate text-[11px] font-medium text-foreground">{label}</span>
        ) : null}
        <div class="h-1.5 w-full overflow-hidden rounded-full bg-border">
          <div
            class="h-full rounded-full bg-primary transition-[width] duration-100"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      <span class="shrink-0 font-mono text-[10.5px] text-muted-foreground">
        {formatDurationMs(measuredMs)}
      </span>

      {!compact ? (
        <button
          type="button"
          onClick={cycleSpeed}
          title={t("audioSpeedTip", "Playback speed")}
          class="shrink-0 cursor-pointer rounded border border-border bg-card px-1 py-0.5 font-mono text-[10px] text-muted-foreground hover:text-foreground"
        >
          {`${speed}x`}
        </button>
      ) : null}
    </div>
  );
}

export function AudioClipCard({
  item,
  isPlaying,
  t,
  onPlay,
  onStop,
}: {
  item: AudioClipItem;
  isPlaying: boolean;
  t: TranslateFn;
  onPlay: (clipId: string, speed: number) => void;
  onStop: () => void;
}) {
  const [speed, setSpeed] = useState<number>(item.speed || 1.0);
  const title = item.label || t("audioClipTitle", "Audio Clip");

  const handleSpeedClick = (nextSpeed: number) => {
    setSpeed(nextSpeed);
    if (isPlaying) {
      onPlay(item.clipId, nextSpeed);
    }
  };

  return (
    <div
      class="msg msg-audio-clip flex flex-col gap-1.5 rounded-lg border border-accent-border bg-card p-2.5"
      data-clip-id={item.clipId}
      data-playing={isPlaying ? "1" : "0"}
    >
      <div class="flex items-center justify-between gap-2">
        <div class="flex min-w-0 items-center gap-1.5">
          <span class="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground">
            {item.hideTranscript ? (
              <Headphones class="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <Volume2 class="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </span>
          <span class="truncate text-xs font-semibold text-foreground">{title}</span>
        </div>

        <div class="flex shrink-0 items-center gap-1">
          {item.lang ? <Badge variant="secondary">{item.lang}</Badge> : null}
        </div>
      </div>

      <div class="flex items-center justify-between gap-2 rounded-md border border-border/80 bg-muted/60 px-2 py-1.5">
        <Button
          size="sm"
          variant={isPlaying ? "destructive" : "default"}
          class="audio-clip-play-btn h-7 px-2.5 text-xs"
          onClick={() => (isPlaying ? onStop() : onPlay(item.clipId, speed))}
        >
          {isPlaying ? (
            <>
              <Square class="h-3 w-3" aria-hidden="true" />
              <span>{t("stopAudioBtn", "Stop")}</span>
            </>
          ) : (
            <>
              <Play class="h-3 w-3" aria-hidden="true" />
              <span>{t("playAudioBtn", "Play")}</span>
            </>
          )}
        </Button>

        <div class="flex items-center gap-1" role="group" aria-label={t("audioSpeedTip", "Playback speed")}>
          {SPEED_OPTIONS.map((rate) => {
            const active = Math.abs(speed - rate) < 0.05;
            return (
              <button
                key={rate}
                type="button"
                onClick={() => handleSpeedClick(rate)}
                class={cn(
                  "cursor-pointer rounded px-1.5 py-0.5 font-mono text-[10.5px] transition-colors",
                  active
                    ? "bg-primary text-primary-foreground"
                    : "bg-card text-muted-foreground hover:text-foreground",
                )}
              >
                {`${rate}x`}
              </button>
            );
          })}
        </div>
      </div>

      {item.text ? (
        item.hideTranscript ? (
          <details class="audio-transcript group rounded-md border border-border/70 bg-muted/40 px-2 py-1 text-[11.5px] text-muted-foreground">
            <summary class="flex cursor-pointer list-none items-center gap-1 select-none font-medium text-foreground/80 [&::-webkit-details-marker]:hidden">
              <ChevronRight
                class="h-3 w-3 shrink-0 transition-transform duration-150 group-open:rotate-90"
                aria-hidden="true"
              />
              <span>{t("showTranscriptBtn", "Show transcript")}</span>
            </summary>
            <div class="mt-1 whitespace-pre-wrap break-words border-t border-border/50 pt-1 text-xs leading-relaxed text-foreground">
              {item.text}
            </div>
          </details>
        ) : (
          <div class="whitespace-pre-wrap break-words text-xs leading-relaxed text-muted-foreground">
            {item.text}
          </div>
        )
      ) : null}
    </div>
  );
}
