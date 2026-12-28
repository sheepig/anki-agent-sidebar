import { Check, ChevronRight, FileText, Loader2, Square, Volume2, X } from "lucide-preact";
import { memo } from "preact/compat";
import { useCallback, useEffect, useMemo, useRef } from "preact/hooks";
import { AudioClipCard, InlineBase64AudioPlayer } from "@/components/AudioClipCard";
import { Button } from "@/components/ui/button";
import { renderMarkdown } from "@/lib/markdown";
import type {
  ActivityStep,
  AssistantTurnItem,
  AudioClipItem,
  ChatItem,
  InjectedCardContextPayload,
  NewCardProposalItem,
  NotePatchProposalItem,
  PermissionCardItem,
  TranslateFn,
  UserMessageItem,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const AUTO_SCROLL_THRESHOLD_PX = 48;

function InjectedCardContextChip({
  context,
  t,
}: {
  context: InjectedCardContextPayload;
  t: TranslateFn;
}) {
  const fields = Array.isArray(context.fields) ? context.fields : [];
  if (fields.length === 0) return null;

  const summaryTitle = t("cardInjectionSummary", "Card context · {count} fields").replace(
    "{count}",
    String(fields.length),
  );
  const fieldNamesPreview = fields.map((f) => f.name).join(", ");
  const metaParts = [
    context.deckName || "",
    context.noteType || "",
    context.noteId ? `#${context.noteId}` : "",
  ].filter(Boolean);

  return (
    <details class="msg-injected-context group w-full rounded-md border border-border/75 bg-muted/45 px-2 py-1 text-[11.5px] text-muted-foreground">
      <summary class="flex cursor-pointer list-none items-center gap-1.5 select-none [&::-webkit-details-marker]:hidden">
        <ChevronRight
          class="h-3 w-3 shrink-0 transition-transform duration-150 group-open:rotate-90"
          aria-hidden="true"
        />
        <FileText class="h-3 w-3 shrink-0 opacity-80" aria-hidden="true" />
        <span class="shrink-0 font-medium text-foreground/85">{summaryTitle}</span>
        <span class="min-w-0 flex-1 truncate font-mono text-[10.5px] opacity-75">
          {fieldNamesPreview}
        </span>
      </summary>

      <div class="mt-1.5 flex max-h-48 flex-col gap-1.5 overflow-y-auto border-t border-border/60 pt-1.5">
        {metaParts.length > 0 ? (
          <div class="truncate font-mono text-[10.5px] text-muted-foreground/85">
            {metaParts.join(" · ")}
          </div>
        ) : null}
        {fields.map((field) => (
          <div key={field.name} class="flex flex-col gap-0.5">
            <span class="font-mono text-[10.5px] font-semibold text-foreground/90">
              {field.name}
            </span>
            {field.value ? (
              <div class="whitespace-pre-wrap break-words text-[11px] leading-snug text-muted-foreground">
                {field.value}
              </div>
            ) : (
              <div class="text-[11px] italic text-muted-foreground/70">
                {t("cardInjectionEmptyField", "(empty)")}
              </div>
            )}
          </div>
        ))}
      </div>
    </details>
  );
}

function DiffBlock({ diffText, beforeVal, afterVal }: { diffText?: string; beforeVal?: string; afterVal?: string }) {
  const rawLines = diffText ? String(diffText).split("\n") : [];
  const filtered = rawLines.filter(
    (line) => !line.startsWith("---") && !line.startsWith("+++") && !line.startsWith("@@"),
  );

  if (filtered.length > 0) {
    return (
      <div class="overflow-x-auto rounded-md border border-border bg-muted font-mono text-[11px] leading-snug">
        {filtered.map((line, idx) => (
          <div
            key={idx}
            class={cn(
              "whitespace-pre-wrap break-words px-2 py-0.5",
              line.startsWith("+") && "bg-success-soft text-success",
              line.startsWith("-") && "bg-destructive-soft text-destructive",
            )}
          >
            {line}
          </div>
        ))}
      </div>
    );
  }

  return (
    <div class="overflow-x-auto rounded-md border border-border bg-muted font-mono text-[11px] leading-snug">
      {beforeVal ? (
        <div class="whitespace-pre-wrap break-words bg-destructive-soft px-2 py-0.5 text-destructive">
          {`- ${beforeVal}`}
        </div>
      ) : null}
      <div class="whitespace-pre-wrap break-words bg-success-soft px-2 py-0.5 text-success">
        {`+ ${afterVal || ""}`}
      </div>
    </div>
  );
}

const UserMessageRow = memo(function UserMessageRow({
  item,
  t,
}: {
  item: UserMessageItem;
  t: TranslateFn;
}) {
  const hasInjected = Boolean(
    item.injectedContext &&
      Array.isArray(item.injectedContext.fields) &&
      item.injectedContext.fields.length > 0,
  );
  const bubble = (
    <div class="msg user ml-auto flex max-w-[88%] flex-col gap-1.5 whitespace-pre-wrap break-words rounded-lg border border-accent-border bg-accent px-2.5 py-1.5 text-[13px] text-foreground">
      {item.audio ? (
        <InlineBase64AudioPlayer
          data={item.audio.data}
          mimeType={item.audio.mimeType}
          durationMs={item.audio.durationMs}
          label={t("voiceMessageLabel", "Voice message")}
          compact
          t={t}
        />
      ) : null}
      {item.text ? <div>{item.text}</div> : null}
    </div>
  );
  if (hasInjected && item.injectedContext) {
    return (
      <div class="flex flex-col items-end gap-1">
        <InjectedCardContextChip context={item.injectedContext} t={t} />
        {bubble}
      </div>
    );
  }
  return bubble;
});

function compactThoughtPreview(raw: string): string {
  const cleaned = raw.replace(/\s+/g, " ").trim();
  if (cleaned.length <= 160) return cleaned;
  return `…${cleaned.slice(-159).trimStart()}`;
}

function LiveActivityTimeline({
  steps,
  pending,
  hasReplyText,
  statusText,
  t,
}: {
  steps: ActivityStep[];
  pending: boolean;
  hasReplyText: boolean;
  statusText: string;
  t: TranslateFn;
}) {
  const hasRunning = steps.some((s) => s.status === "running");
  const displaySteps: ActivityStep[] =
    pending && !hasReplyText && !hasRunning
      ? [
          ...steps,
          {
            key: "__active_thinking__",
            kind: "thought",
            title: statusText || t("thinkingStatus", "Thinking..."),
            detail: "",
            status: "running",
          },
        ]
      : steps;

  if (displaySteps.length === 0) return null;

  return (
    <div
      class="msg-activity flex flex-col py-0.5"
      role="status"
      aria-live="polite"
    >
      {displaySteps.map((step, idx) => {
        const isLast = idx === displaySteps.length - 1;
        const isRunning = step.status === "running";
        const isFailed = step.status === "failed";
        const showDetail =
          step.kind === "thought"
            ? isRunning && Boolean(step.detail.trim())
            : !isRunning && isFailed
              ? Boolean(step.detail.trim())
              : isRunning && Boolean(step.detail.trim());

        return (
          <div
            key={step.key}
            class={cn(
              "msg-activity-step relative flex items-start gap-2",
              !isLast && "pb-2",
            )}
          >
            {!isLast ? (
              <span
                class="pointer-events-none absolute top-4 bottom-0 left-[7px] w-px bg-border"
                aria-hidden="true"
              />
            ) : null}

            <span class="relative z-10 mt-0.5 flex size-4 shrink-0 items-center justify-center">
              {isRunning ? (
                <Loader2
                  class="size-3.5 animate-spin text-primary motion-reduce:animate-none"
                  aria-hidden="true"
                />
              ) : isFailed ? (
                <span class="flex size-3.5 items-center justify-center rounded-full bg-destructive-soft text-destructive">
                  <X class="size-2.5" strokeWidth={2.5} aria-hidden="true" />
                </span>
              ) : (
                <span class="flex size-3.5 items-center justify-center rounded-full bg-success-soft text-success">
                  <Check class="size-2.5" strokeWidth={2.5} aria-hidden="true" />
                </span>
              )}
            </span>

            <div class="min-w-0 flex-1">
              <div
                class={cn(
                  "truncate text-[11.5px] leading-4",
                  isRunning
                    ? "font-medium text-foreground"
                    : isFailed
                      ? "font-medium text-destructive"
                      : "text-muted-foreground",
                )}
              >
                {step.title}
              </div>
              {showDetail ? (
                <div
                  class={cn(
                    "mt-0.5 text-[11px] leading-snug text-muted-foreground/80",
                    step.kind === "thought" ? "line-clamp-2 break-words" : "truncate",
                  )}
                >
                  {step.kind === "thought" ? compactThoughtPreview(step.detail) : step.detail}
                </div>
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
}

const AssistantMessageCard = memo(function AssistantMessageCard({
  item,
  isSpeaking,
  t,
  onPlayText,
  onStopAudio,
}: {
  item: AssistantTurnItem;
  isSpeaking: boolean;
  t: TranslateFn;
  onPlayText: (clipId: string, text: string) => void;
  onStopAudio: () => void;
}) {
  const hasRunningStep = item.activitySteps.some((s) => s.status === "running");
  const showActivity = item.pending && (!item.hasReplyText || hasRunningStep);
  const html = useMemo(
    () => (item.bodyMarkdown ? renderMarkdown(item.bodyMarkdown) : ""),
    [item.bodyMarkdown],
  );
  const canSpeak = !item.pending && Boolean(item.bodyMarkdown.trim());

  return (
    <div
      class={cn(
        "msg assistant flex flex-col gap-1.5 rounded-lg border border-border bg-card px-2.5 py-2 text-foreground",
        item.pending && "is-pending",
      )}
    >
      {showActivity ? (
        <LiveActivityTimeline
          steps={item.activitySteps}
          pending={item.pending}
          hasReplyText={item.hasReplyText}
          statusText={item.statusText}
          t={t}
        />
      ) : null}

      {item.audioBlocks.length > 0 ? (
        <div class="msg-audio-blocks flex flex-col gap-1">
          {item.audioBlocks.map((block, idx) => (
            <InlineBase64AudioPlayer
              key={idx}
              data={block.data}
              mimeType={block.mimeType}
              label={t("agentAudioLabel", "Agent audio")}
              t={t}
            />
          ))}
        </div>
      ) : null}

      {item.mutedNotice ? (
        <div class="msg-body md-content is-muted text-xs italic text-muted-foreground">
          {item.mutedNotice}
        </div>
      ) : html ? (
        <div
          class="msg-body md-content break-words text-[13px] leading-relaxed"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      ) : null}

      {canSpeak ? (
        <div class="flex items-center justify-end pt-0.5">
          <button
            type="button"
            class={cn(
              "msg-speak-btn inline-flex h-6 w-6 cursor-pointer items-center justify-center rounded transition-colors",
              isSpeaking
                ? "bg-destructive-soft text-destructive"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
            title={isSpeaking ? t("stopAudioBtn", "Stop") : t("readAloudBtn", "Listen")}
            aria-label={isSpeaking ? t("stopAudioBtn", "Stop") : t("readAloudBtn", "Listen")}
            onClick={() => (isSpeaking ? onStopAudio() : onPlayText(item.id, item.bodyMarkdown))}
          >
            {isSpeaking ? (
              <Square class="h-3 w-3" aria-hidden="true" />
            ) : (
              <Volume2 class="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
        </div>
      ) : null}
    </div>
  );
});

const PermissionCard = memo(function PermissionCard({
  item,
  t,
  onRespond,
}: {
  item: PermissionCardItem;
  t: TranslateFn;
  onRespond: (requestId: string, optionId: string, label: string, cancelled: boolean) => void;
}) {
  return (
    <div
      class="msg msg-permission flex flex-col gap-1.5 rounded-lg border border-warning-border bg-warning-soft/50 px-2.5 py-2"
      data-request-id={item.requestId}
      data-pending={item.pending ? "1" : "0"}
    >
      <div class="text-xs font-semibold text-foreground">
        {t("permissionRequestTitle", "Agent requests permission")}
      </div>
      {item.title ? <div class="break-words text-xs text-muted-foreground">{item.title}</div> : null}
      <div class="flex flex-wrap gap-1.5">
        {item.options.length > 0 ? (
          item.options.map((opt) => {
            const kind = String(opt.kind || "");
            const variant = kind.startsWith("allow")
              ? "default"
              : kind.startsWith("reject")
                ? "destructive"
                : "outline";
            return (
              <Button
                key={opt.optionId}
                size="sm"
                variant={variant}
                disabled={!item.pending}
                onClick={() => onRespond(item.requestId, opt.optionId, opt.name || opt.optionId, false)}
              >
                {opt.name || opt.optionId}
              </Button>
            );
          })
        ) : (
          <Button
            size="sm"
            variant="destructive"
            disabled={!item.pending}
            onClick={() => onRespond(item.requestId, "", "", true)}
          >
            {t("permissionCancelledNote", "Cancelled")}
          </Button>
        )}
      </div>
      <div class="msg-permission-result text-[11.5px] text-muted-foreground" hidden={!item.resultText}>
        {item.resultText}
      </div>
    </div>
  );
});

function ProposalStatusText({
  status,
  errorText,
  t,
}: {
  status: string;
  errorText: string;
  t: TranslateFn;
}) {
  if (status !== "applied" && status !== "rejected" && status !== "error") return null;
  const text =
    status === "applied"
      ? t("proposalAppliedNote", "Applied to Anki (Cmd+Z / Ctrl+Z to Undo).")
      : status === "rejected"
        ? t("proposalDismissedNote", "Dismissed.")
        : errorText || t("unknownError", "Unknown error");

  return (
    <div
      class={cn(
        "proposal-status text-[11.5px] font-medium",
        status === "applied"
          ? "is-applied text-success"
          : status === "error"
            ? "is-error text-destructive"
            : "is-rejected text-muted-foreground",
      )}
    >
      {text}
    </div>
  );
}

const NotePatchCard = memo(function NotePatchCard({
  item,
  t,
  onApply,
  onDismiss,
}: {
  item: NotePatchProposalItem;
  t: TranslateFn;
  onApply: (proposalId: string) => void;
  onDismiss: (proposalId: string) => void;
}) {
  const settled = item.status === "applied" || item.status === "rejected";
  return (
    <div
      class="msg msg-proposal flex flex-col gap-1.5 rounded-lg border border-accent-border border-l-[3px] border-l-primary bg-card p-2.5"
      data-proposal-id={item.proposalId}
      data-status={item.status}
    >
      <div class="flex items-center justify-between gap-2">
        <span class="text-xs font-semibold text-foreground">
          {t("proposalPatchTitle", "Card Update Proposal")}
        </span>
        <span class="text-[11px] font-mono text-muted-foreground">#{item.noteId}</span>
      </div>
      {item.reason ? <div class="text-xs text-muted-foreground">{item.reason}</div> : null}

      {item.fieldPatches.map((patch, idx) => (
        <div key={idx} class="flex flex-col gap-1">
          <div class="text-[11px] font-semibold text-foreground">{patch.fieldName || ""}</div>
          <DiffBlock diffText={patch.diff} beforeVal={patch.before} afterVal={patch.after} />
        </div>
      ))}

      {item.addTags.length > 0 ? (
        <div class="text-[11.5px] font-mono text-accent-foreground">
          {`+tags: ${item.addTags.join(", ")}`}
        </div>
      ) : null}

      {!settled ? (
        <div class="proposal-actions flex items-center gap-1.5 pt-0.5">
          <Button
            size="sm"
            variant="default"
            disabled={item.submitting}
            onClick={() => onApply(item.proposalId)}
          >
            {t("applyPatchBtn", "Apply to Card")}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={item.submitting}
            onClick={() => onDismiss(item.proposalId)}
          >
            {t("dismissPatchBtn", "Dismiss")}
          </Button>
        </div>
      ) : null}

      <ProposalStatusText status={item.status} errorText={item.errorText} t={t} />
    </div>
  );
});

const NewCardCard = memo(function NewCardCard({
  item,
  t,
  onApply,
  onDismiss,
}: {
  item: NewCardProposalItem;
  t: TranslateFn;
  onApply: (proposalId: string) => void;
  onDismiss: (proposalId: string) => void;
}) {
  const settled = item.status === "applied" || item.status === "rejected";
  return (
    <div
      class="msg msg-proposal flex flex-col gap-1.5 rounded-lg border border-accent-border border-l-[3px] border-l-primary bg-card p-2.5"
      data-proposal-id={item.proposalId}
      data-status={item.status}
    >
      <div class="flex items-center justify-between gap-2">
        <span class="text-xs font-semibold text-foreground">
          {t("proposalNewCardTitle", "New Card Proposal")}
        </span>
        <span class="truncate text-[11px] text-muted-foreground">
          {`${item.deckName} · ${item.noteType}`}
        </span>
      </div>
      {item.reason ? <div class="text-xs text-muted-foreground">{item.reason}</div> : null}

      {Object.entries(item.fields).map(([fname, fval]) => (
        <div key={fname} class="flex flex-col gap-1">
          <div class="text-[11px] font-semibold text-foreground">{fname}</div>
          <DiffBlock afterVal={fval} />
        </div>
      ))}

      {!settled ? (
        <div class="proposal-actions flex items-center gap-1.5 pt-0.5">
          <Button
            size="sm"
            variant="default"
            disabled={item.submitting}
            onClick={() => onApply(item.proposalId)}
          >
            {t("createCardBtn", "Add Card")}
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={item.submitting}
            onClick={() => onDismiss(item.proposalId)}
          >
            {t("dismissPatchBtn", "Dismiss")}
          </Button>
        </div>
      ) : null}

      <ProposalStatusText status={item.status} errorText={item.errorText} t={t} />
    </div>
  );
});

export interface MessageListProps {
  items: ChatItem[];
  playingClipId: string;
  t: TranslateFn;
  onRespondPermission: (requestId: string, optionId: string, label: string, cancelled: boolean) => void;
  onApplyNotePatch: (proposalId: string) => void;
  onDismissNotePatch: (proposalId: string) => void;
  onApplyNewCard: (proposalId: string) => void;
  onDismissNewCard: (proposalId: string) => void;
  onPlayAudioClip: (item: AudioClipItem, speed: number) => void;
  onPlayMessageAudio: (clipId: string, text: string) => void;
  onStopAudio: () => void;
}

export function MessageList({
  items,
  playingClipId,
  t,
  onRespondPermission,
  onApplyNotePatch,
  onDismissNotePatch,
  onApplyNewCard,
  onDismissNewCard,
  onPlayAudioClip,
  onPlayMessageAudio,
  onStopAudio,
}: MessageListProps) {
  const scrollRef = useRef<HTMLElement>(null);
  const shouldAutoScrollRef = useRef(true);
  const lastUserIdRef = useRef<string | null>(null);

  const handleScroll = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    shouldAutoScrollRef.current = distanceFromBottom <= AUTO_SCROLL_THRESHOLD_PX;
  }, []);

  useEffect(() => {
    if (items.length === 0) {
      shouldAutoScrollRef.current = true;
      lastUserIdRef.current = null;
      return;
    }

    let latestUserId: string | null = null;
    for (let i = items.length - 1; i >= 0; i -= 1) {
      if (items[i].kind === "user") {
        latestUserId = items[i].id;
        break;
      }
    }
    if (latestUserId && latestUserId !== lastUserIdRef.current) {
      lastUserIdRef.current = latestUserId;
      shouldAutoScrollRef.current = true;
    }

    const el = scrollRef.current;
    if (el && shouldAutoScrollRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [items]);

  return (
    <div class="relative flex min-h-0 flex-1 flex-col overflow-hidden">
      <div
        id="empty-state"
        hidden={items.length > 0}
        class="flex flex-1 items-center justify-center px-6 text-center"
      >
        <p class="max-w-[260px] text-xs leading-relaxed text-muted-foreground">
          {t(
            "emptyStateHint",
            "Pick a quick action below, or enter a message to start with the active card.",
          )}
        </p>
      </div>

      <main
        id="messages"
        ref={scrollRef}
        onScroll={handleScroll}
        class={cn(
          "flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-2.5 py-2",
          items.length === 0 && "hidden",
        )}
      >
        {items.map((item) => {
          if (item.kind === "user") {
            return <UserMessageRow key={item.id} item={item} t={t} />;
          }
          if (item.kind === "system") {
            return (
              <div
                key={item.id}
                class="msg system mx-auto max-w-[94%] rounded-md border border-border bg-muted px-2.5 py-1 text-center text-[11.5px] text-muted-foreground"
              >
                {item.text}
              </div>
            );
          }
          if (item.kind === "error") {
            return (
              <div
                key={item.id}
                class="msg error whitespace-pre-wrap break-words rounded-lg border border-destructive-border bg-destructive-soft px-2.5 py-2 text-xs text-destructive"
              >
                {item.text}
              </div>
            );
          }
          if (item.kind === "assistant") {
            return (
              <AssistantMessageCard
                key={item.id}
                item={item}
                isSpeaking={playingClipId === item.id}
                t={t}
                onPlayText={onPlayMessageAudio}
                onStopAudio={onStopAudio}
              />
            );
          }
          if (item.kind === "audio_clip") {
            return (
              <AudioClipCard
                key={item.id}
                item={item}
                isPlaying={playingClipId === item.clipId}
                t={t}
                onPlay={(_clipId, speed) => onPlayAudioClip(item, speed)}
                onStop={onStopAudio}
              />
            );
          }
          if (item.kind === "permission") {
            return <PermissionCard key={item.id} item={item} t={t} onRespond={onRespondPermission} />;
          }
          if (item.kind === "note_patch_proposal") {
            return (
              <NotePatchCard
                key={item.id}
                item={item}
                t={t}
                onApply={onApplyNotePatch}
                onDismiss={onDismissNotePatch}
              />
            );
          }
          return (
            <NewCardCard
              key={item.id}
              item={item}
              t={t}
              onApply={onApplyNewCard}
              onDismiss={onDismissNewCard}
            />
          );
        })}
      </main>
    </div>
  );
}
