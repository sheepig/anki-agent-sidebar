import type { ModeEditorForm } from "@/components/SettingsModesPanel";
import { normalizeQuickActions } from "@/lib/template";
import type {
  AssistantTurnItem,
  ChatItem,
  StudyMode,
  ToolCallItem,
  TranslateFn,
} from "@/lib/types";

let itemSeq = 0;

export function nextItemId(prefix: string): string {
  itemSeq += 1;
  return `${prefix}_${itemSeq}`;
}

export function createAssistantTurn(id: string, statusText: string): AssistantTurnItem {
  return {
    id,
    kind: "assistant",
    pending: true,
    statusText,
    thoughtText: "",
    tools: [],
    bodyMarkdown: "",
    mutedNotice: "",
    hasReplyText: false,
  };
}

export function makeModeForm(
  mode: StudyMode,
  prev?: ModeEditorForm,
  preserveQuickActionIndex = false,
): ModeEditorForm {
  const quickActions = normalizeQuickActions(mode.quickActions);
  const sameMode = prev && prev.editingModeId === mode.id;
  const activeQuickActionIndex =
    preserveQuickActionIndex && sameMode && quickActions.length > 0
      ? Math.max(0, Math.min(prev.activeQuickActionIndex, quickActions.length - 1))
      : 0;
  return {
    editingModeId: mode.id,
    creatingNewMode: false,
    name: mode.name || "",
    outputFormat: mode.outputFormat || "markdown",
    quickActions,
    activeQuickActionIndex,
    dirty: false,
  };
}

export function insertBeforeTurn(
  items: ChatItem[],
  turnId: string | null,
  card: ChatItem,
): ChatItem[] {
  if (turnId) {
    const idx = items.findIndex((it) => it.id === turnId);
    if (idx >= 0) {
      const copy = items.slice();
      copy.splice(idx, 0, card);
      return copy;
    }
  }
  return [...items, card];
}

export function disablePendingPermissions(items: ChatItem[], noteText: string): ChatItem[] {
  let changed = false;
  const next = items.map((it) => {
    if (it.kind === "permission" && it.pending) {
      changed = true;
      return {
        ...it,
        pending: false,
        resultText: it.resultText || noteText,
      };
    }
    return it;
  });
  return changed ? next : items;
}

export function applyAcpUpdateToMessages(
  prev: ChatItem[],
  activeTurnId: string | null,
  payload: Record<string, unknown>,
  t: TranslateFn,
): { items: ChatItem[]; turnId: string } {
  const kind = payload.updateType as string;
  const chunkText = (payload.text as string) || "";
  let turnId = activeTurnId;
  let list = prev;

  if (!turnId || !prev.some((it) => it.id === turnId && it.kind === "assistant")) {
    turnId = nextItemId("asst");
    list = [...prev, createAssistantTurn(turnId, t("thinkingStatus", "Thinking..."))];
  }

  const items = list.map((it) => {
    if (it.id !== turnId || it.kind !== "assistant") return it;
    if (kind === "agent_message_chunk" || kind === "agent_message") {
      return {
        ...it,
        pending: false,
        statusText: "",
        bodyMarkdown: it.bodyMarkdown + chunkText,
        hasReplyText: true,
      };
    }
    if (kind === "agent_thought_chunk") {
      return {
        ...it,
        thoughtText: it.thoughtText + chunkText,
        statusText: it.hasReplyText ? it.statusText : t("thinkingStatus", "Thinking..."),
      };
    }
    const toolKey = (payload.toolCallId as string) || (payload.title as string) || "tool";
    const rawStatus = String(payload.status || "in_progress").toLowerCase();
    const status: ToolCallItem["status"] =
      rawStatus === "completed" || rawStatus === "done"
        ? "completed"
        : rawStatus === "failed" || rawStatus === "error"
          ? "failed"
          : "running";
    const existingIdx = it.tools.findIndex((row) => row.key === toolKey);
    const nextTools = it.tools.slice();
    if (existingIdx >= 0) {
      const prevRow = nextTools[existingIdx];
      nextTools[existingIdx] = {
        ...prevRow,
        status,
        title: (payload.title as string) || prevRow.title,
        detail: (payload.detail as string) || prevRow.detail,
      };
    } else {
      nextTools.push({
        key: toolKey,
        title: (payload.title as string) || toolKey,
        status,
        detail: (payload.detail as string) || "",
      });
    }
    return { ...it, tools: nextTools };
  });

  return { items, turnId };
}

export function applyTurnDoneToMessages(
  prev: ChatItem[],
  turnId: string | null,
  payload: Record<string, unknown>,
  t: TranslateFn,
): ChatItem[] {
  const withPerms = disablePendingPermissions(prev, t("permissionCancelledNote", "Cancelled"));
  if (!turnId) return withPerms;

  const out: ChatItem[] = [];
  for (const it of withPerms) {
    if (it.id !== turnId || it.kind !== "assistant") {
      out.push(it);
      continue;
    }
    let bodyMarkdown = it.bodyMarkdown;
    let hasReplyText = it.hasReplyText;
    if (typeof payload.cleanedText === "string") {
      const cleaned = payload.cleanedText.trim();
      if (cleaned) {
        bodyMarkdown = payload.cleanedText;
        hasReplyText = true;
      } else {
        bodyMarkdown = "";
        hasReplyText = false;
      }
    } else if (!hasReplyText && typeof payload.fallbackText === "string" && payload.fallbackText) {
      bodyMarkdown = payload.fallbackText;
      hasReplyText = true;
    }

    if (!hasReplyText) {
      const hasThoughts = Boolean(it.thoughtText.trim());
      if (
        (Boolean(payload.suppressed) || Boolean(payload.hasProposals)) &&
        it.tools.length === 0 &&
        !hasThoughts
      ) {
        continue;
      }
      const notice =
        payload.stopReason === "cancelled"
          ? t("cancelledNotice", "Stopped.")
          : t("noReplyNotice", "Agent finished without a text reply.");
      out.push({
        ...it,
        pending: false,
        statusText: "",
        bodyMarkdown: "",
        mutedNotice: notice,
        hasReplyText: false,
      });
      continue;
    }

    out.push({
      ...it,
      pending: false,
      statusText: "",
      bodyMarkdown,
      hasReplyText: true,
    });
  }
  return out;
}

export function applyTurnErrorToMessages(
  prev: ChatItem[],
  turnId: string | null,
  errorMessage: string,
  t: TranslateFn,
): ChatItem[] {
  const withPerms = disablePendingPermissions(prev, t("permissionCancelledNote", "Cancelled"));
  const next: ChatItem[] = [];
  for (const it of withPerms) {
    if (it.id === turnId && it.kind === "assistant") {
      const hasThoughts = Boolean(it.thoughtText.trim());
      if (!it.hasReplyText && it.tools.length === 0 && !hasThoughts) {
        continue;
      }
      next.push({ ...it, pending: false, statusText: "" });
      continue;
    }
    next.push(it);
  }
  next.push({ id: nextItemId("err"), kind: "error", text: errorMessage });
  return next;
}
