import { MessageSquarePlus, Send } from "lucide-preact";
import type { JSX, RefObject } from "preact";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { TranslateFn } from "@/lib/types";

export interface ComposerProps {
  value: string;
  isStreaming: boolean;
  inputRef: RefObject<HTMLTextAreaElement>;
  t: TranslateFn;
  onChange: (value: string) => void;
  onSend: () => void;
  onCancel: () => void;
  onReset: () => void;
}

export function Composer({
  value,
  isStreaming,
  inputRef,
  t,
  onChange,
  onSend,
  onCancel,
  onReset,
}: ComposerProps) {
  const newChatTitle = t("newChatTip", "Start a new chat");
  const hasInput = Boolean(value.trim());

  return (
    <footer class="flex shrink-0 flex-col gap-1.5 border-t border-border bg-card px-2.5 py-2">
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
