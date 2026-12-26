import { Pencil, Zap } from "lucide-preact";
import type { JSX } from "preact";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { VarPickerPopover } from "@/components/VarPickerPopover";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  detectSlashTrigger,
  getEffectiveVariables,
  hasTemplateVars,
  resolveTemplate,
} from "@/lib/template";
import type { CardVariable, QuickAction, StudyMode, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface ModeEditorForm {
  editingModeId: string;
  creatingNewMode: boolean;
  name: string;
  outputFormat: string;
  quickActions: QuickAction[];
  activeQuickActionIndex: number;
  dirty: boolean;
}

export type ModeFormUpdater =
  | Partial<ModeEditorForm>
  | ((prev: ModeEditorForm) => ModeEditorForm);

export interface SettingsModesPanelProps {
  active: boolean;
  modes: StudyMode[];
  form: ModeEditorForm;
  cardVariables: CardVariable[];
  hasActiveCard: boolean;
  noteTypeFields: Record<string, string[]>;
  activeNoteType: string;
  t: TranslateFn;
  onSelectModeToEdit: (modeId: string) => void;
  onStartNewMode: () => void;
  onUpdateForm: (updater: ModeFormUpdater) => void;
  onSaveMode: () => void;
  onResetMode: () => void;
  onDeleteMode: () => void;
}

interface PickerState {
  open: boolean;
  start: number;
  end: number;
  query: string;
  activeIndex: number;
  anchorRect: { left: number; top: number; bottom: number; width: number } | null;
}

export function SettingsModesPanel({
  active,
  modes,
  form,
  cardVariables,
  hasActiveCard,
  noteTypeFields,
  activeNoteType,
  t,
  onSelectModeToEdit,
  onStartNewMode,
  onUpdateForm,
  onSaveMode,
  onResetMode,
  onDeleteMode,
}: SettingsModesPanelProps) {
  const nameInputRef = useRef<HTMLInputElement>(null);
  const qaLabelRef = useRef<HTMLInputElement>(null);
  const qaPromptRef = useRef<HTMLTextAreaElement>(null);
  const [focusQaNext, setFocusQaNext] = useState(false);

  const [picker, setPicker] = useState<PickerState>({
    open: false,
    start: 0,
    end: 0,
    query: "",
    activeIndex: 0,
    anchorRect: null,
  });

  useEffect(() => {
    if (focusQaNext && qaLabelRef.current) {
      qaLabelRef.current.focus();
      setFocusQaNext(false);
    }
  }, [focusQaNext, form.activeQuickActionIndex, form.quickActions.length]);

  useEffect(() => {
    if (!active && picker.open) {
      setPicker((prev) => ({ ...prev, open: false }));
    }
  }, [active, picker.open]);

  const allVars = useMemo(
    () => getEffectiveVariables(cardVariables, noteTypeFields, activeNoteType),
    [cardVariables, noteTypeFields, activeNoteType],
  );

  const filteredVars = useMemo(() => {
    const q = picker.query.trim().toLowerCase();
    if (!q) return allVars;
    return allVars.filter(
      (v) =>
        v.name.toLowerCase().includes(q) || (v.preview && v.preview.toLowerCase().includes(q)),
    );
  }, [allVars, picker.query]);

  const clampedPickerIdx =
    filteredVars.length > 0 ? Math.min(picker.activeIndex, filteredVars.length - 1) : 0;

  const editingMode = !form.creatingNewMode
    ? modes.find((m) => m.id === form.editingModeId) || null
    : null;
  const showReset = Boolean(editingMode && editingMode.isBuiltin && editingMode.isCustomized);
  const showDelete = Boolean(editingMode && !editingMode.isBuiltin);

  const items = form.quickActions;
  const activeIdx =
    items.length > 0
      ? Math.max(0, Math.min(form.activeQuickActionIndex, items.length - 1))
      : 0;
  const activeQa = items[activeIdx] || null;

  const updateActiveQa = (patch: Partial<QuickAction>) => {
    onUpdateForm((prev) => {
      const idx =
        prev.quickActions.length > 0
          ? Math.max(0, Math.min(prev.activeQuickActionIndex, prev.quickActions.length - 1))
          : 0;
      const next = prev.quickActions.map((entry, i) =>
        i === idx ? { ...entry, ...patch } : entry,
      );
      return { ...prev, quickActions: next, dirty: true };
    });
  };

  const openPickerForTextarea = (
    el: HTMLTextAreaElement,
    opts?: { start?: number; end?: number; query?: string },
  ) => {
    const rect = el.getBoundingClientRect();
    setPicker({
      open: true,
      start: opts?.start ?? el.selectionStart ?? el.value.length,
      end: opts?.end ?? el.selectionEnd ?? el.value.length,
      query: opts?.query ?? "",
      activeIndex: 0,
      anchorRect: { left: rect.left, top: rect.top, bottom: rect.bottom, width: rect.width },
    });
  };

  const checkSlashTrigger = (el: HTMLTextAreaElement) => {
    const hit = detectSlashTrigger(el.value, el.selectionStart);
    if (hit) {
      openPickerForTextarea(el, hit);
    } else if (picker.open) {
      setPicker((prev) => ({ ...prev, open: false }));
    }
  };

  const insertVariable = (entry: CardVariable) => {
    const el = qaPromptRef.current;
    if (!el || !activeQa) return;
    const token = entry.token || `{{${entry.name}}}`;
    const currentVal = el.value;
    const before = currentVal.slice(0, picker.start);
    const after = currentVal.slice(picker.end);
    const nextVal = before + token + after;
    const caret = picker.start + token.length;

    updateActiveQa({ prompt: nextVal });
    setPicker((prev) => ({ ...prev, open: false }));

    el.value = nextVal;
    el.focus();
    el.setSelectionRange(caret, caret);
  };

  const promptHasVars = Boolean(activeQa && hasTemplateVars(activeQa.prompt));
  const livePreviewText = !activeQa || !promptHasVars
    ? ""
    : hasActiveCard
      ? `${t("qaPreviewPrefix", "Preview:")} ${resolveTemplate(activeQa.prompt, cardVariables)}`
      : `${t("qaPreviewPrefix", "Preview:")} ${t(
          "varPickerOpenCardHint",
          "Open a card to preview live value",
        )}`;

  const formatTabLabel = (entry: QuickAction, idx: number) =>
    entry.label.trim() || `#${idx + 1}`;

  return (
    <div
      id="panel-modes"
      hidden={!active}
      class="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto p-2.5"
    >
      <Card class="flex flex-col gap-1.5 border-accent-border/80 bg-accent/30 p-2.5">
        <label for="mode-editor-select" class="text-[11.5px] font-medium text-muted-foreground">
          {t("modeSelectLabel", "Template / Study Mode")}
        </label>
        <div class="flex items-center gap-1.5">
          <NativeSelect
            id="mode-editor-select"
            value={form.editingModeId}
            onChange={(e: JSX.TargetedEvent<HTMLSelectElement, Event>) =>
              onSelectModeToEdit(e.currentTarget.value)
            }
          >
            {modes.map((mode) => {
              let tag = t("customTag", "Custom");
              if (mode.isBuiltin) {
                tag = mode.isCustomized
                  ? t("customizedTag", "Customized")
                  : t("builtinTag", "Built-in");
              }
              return (
                <option key={mode.id} value={mode.id}>
                  {`${mode.name} [${tag}]`}
                </option>
              );
            })}
          </NativeSelect>
          <Button
            id="btn-new-mode"
            variant="accentOutline"
            onClick={() => {
              onStartNewMode();
              requestAnimationFrame(() => nameInputRef.current?.focus());
            }}
          >
            {t("newModeBtn", "+ New")}
          </Button>
        </div>
      </Card>

      <Card class="flex flex-col gap-2 p-2.5">
        <CardHeader>
          <Pencil class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>{t("sectionTemplateBasic", "Template Basics")}</span>
        </CardHeader>

        <div class="grid grid-cols-2 gap-2">
          <div class="flex flex-col gap-1">
            <label for="mode-edit-name" class="text-[11.5px] font-medium text-muted-foreground">
              {t("modeNameLabel", "Display Name")}
            </label>
            <Input
              id="mode-edit-name"
              inputRef={nameInputRef}
              type="text"
              value={form.name}
              onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
                onUpdateForm({ name: e.currentTarget.value, dirty: true })
              }
            />
          </div>

          <div class="flex flex-col gap-1">
            <label for="mode-edit-format" class="text-[11.5px] font-medium text-muted-foreground">
              {t("modeFormatLabel", "Output Format")}
            </label>
            <NativeSelect
              id="mode-edit-format"
              value={form.outputFormat}
              onChange={(e: JSX.TargetedEvent<HTMLSelectElement, Event>) =>
                onUpdateForm({ outputFormat: e.currentTarget.value, dirty: true })
              }
            >
              <option value="markdown">markdown</option>
              <option value="quiz_card">quiz_card</option>
              <option value="note_patch">note_patch</option>
              <option value="freeform">freeform</option>
            </NativeSelect>
          </div>
        </div>
      </Card>

      <Card class="flex flex-1 flex-col gap-2 p-2.5">
        <div class="flex items-center justify-between gap-2">
          <CardHeader>
            <Zap class="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>{t("modeQuickActionsLabel", "Quick Actions")}</span>
          </CardHeader>
          <Button
            id="btn-add-quick-action"
            size="xs"
            variant="accentOutline"
            onClick={() => {
              onUpdateForm((prev) => {
                const next = [...prev.quickActions, { label: "", prompt: "" }];
                return {
                  ...prev,
                  quickActions: next,
                  activeQuickActionIndex: next.length - 1,
                  dirty: true,
                };
              });
              setFocusQaNext(true);
            }}
          >
            {t("addQuickActionBtn", "+ Add Button")}
          </Button>
        </div>

        <div class="text-[11px] leading-snug text-muted-foreground">
          {t(
            "quickActionsHint",
            "Edit each button's name and prompt. Type / in prompt to insert {{field}} card variables with live values.",
          )}
        </div>

        <div id="mode-quick-actions-editor" class="flex flex-col gap-2">
          {items.length === 0 ? (
            <div class="rounded-md border border-dashed border-border px-2.5 py-3 text-center text-xs text-muted-foreground">
              {t("qaEmptyHint", "No quick buttons yet. Click + Add Button to create one.")}
            </div>
          ) : (
            <>
              <div class="qa-tabs flex flex-wrap gap-1" role="tablist">
                {items.map((entry, idx) => {
                  const isTabActive = idx === activeIdx;
                  const labelText = formatTabLabel(entry, idx);
                  return (
                    <button
                      key={idx}
                      type="button"
                      role="tab"
                      aria-selected={isTabActive ? "true" : "false"}
                      data-qa-tab-index={String(idx)}
                      title={labelText}
                      onClick={() => onUpdateForm({ activeQuickActionIndex: idx })}
                      class={cn(
                        "qa-tab max-w-[140px] cursor-pointer truncate rounded-md border px-2 py-1 text-[11.5px] font-medium transition-colors",
                        isTabActive
                          ? "is-active border-accent-border bg-accent text-accent-foreground"
                          : "border-border bg-muted/60 text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {labelText}
                    </button>
                  );
                })}
              </div>

              {activeQa ? (
                <div
                  class="quick-action-row flex flex-col gap-1.5 rounded-md border border-border bg-muted/40 p-2"
                  data-qa-index={String(activeIdx)}
                >
                  <div class="flex items-center gap-1.5">
                    <Input
                      inputRef={qaLabelRef}
                      type="text"
                      class="qa-label-input flex-1"
                      value={activeQa.label}
                      placeholder={t("qaLabelPlaceholder", "Button label (e.g. Explain grammar)")}
                      onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
                        updateActiveQa({ label: e.currentTarget.value })
                      }
                    />
                    <Button
                      size="xs"
                      variant="secondary"
                      data-var-picker-trigger="1"
                      onClick={(e: MouseEvent) => {
                        e.preventDefault();
                        const el = qaPromptRef.current;
                        if (el) {
                          el.focus();
                          openPickerForTextarea(el);
                        }
                      }}
                    >
                      {t("insertVarBtn", "+ {{Var}}")}
                    </Button>
                    <Button
                      size="iconSm"
                      variant="ghost"
                      title={t("deleteModeBtn", "Delete")}
                      aria-label={t("deleteModeBtn", "Delete")}
                      onClick={() => {
                        const next = items.filter((_, i) => i !== activeIdx);
                        onUpdateForm({
                          quickActions: next,
                          activeQuickActionIndex: Math.min(activeIdx, Math.max(0, next.length - 1)),
                          dirty: true,
                        });
                      }}
                    >
                      ×
                    </Button>
                  </div>

                  <Textarea
                    textareaRef={qaPromptRef}
                    rows={6}
                    class="qa-prompt-input resize-y font-mono text-xs"
                    value={activeQa.prompt}
                    placeholder={t(
                      "qaPromptPlaceholder",
                      "Prompt sent on click (type / to insert {{field}}, empty = send label)",
                    )}
                    onInput={(e: JSX.TargetedEvent<HTMLTextAreaElement, Event>) => {
                      const el = e.currentTarget;
                      updateActiveQa({ prompt: el.value });
                      checkSlashTrigger(el);
                    }}
                    onClick={(e: JSX.TargetedEvent<HTMLTextAreaElement, MouseEvent>) => {
                      if (picker.open) checkSlashTrigger(e.currentTarget);
                    }}
                    onKeyDown={(e: KeyboardEvent) => {
                      if (!picker.open) return;
                      if (e.key === "ArrowDown") {
                        e.preventDefault();
                        if (filteredVars.length) {
                          setPicker((prev) => ({
                            ...prev,
                            activeIndex: (prev.activeIndex + 1) % filteredVars.length,
                          }));
                        }
                      } else if (e.key === "ArrowUp") {
                        e.preventDefault();
                        if (filteredVars.length) {
                          setPicker((prev) => ({
                            ...prev,
                            activeIndex:
                              (prev.activeIndex - 1 + filteredVars.length) % filteredVars.length,
                          }));
                        }
                      } else if (e.key === "Enter" || e.key === "Tab") {
                        if (filteredVars.length) {
                          e.preventDefault();
                          insertVariable(filteredVars[clampedPickerIdx] || filteredVars[0]);
                        }
                      } else if (e.key === "Escape") {
                        e.preventDefault();
                        setPicker((prev) => ({ ...prev, open: false }));
                      }
                    }}
                  />

                  <div
                    hidden={!promptHasVars}
                    class="qa-live-preview rounded-md border border-accent-border/70 bg-accent/40 px-2 py-1 text-[11px] text-accent-foreground"
                  >
                    {livePreviewText}
                  </div>
                </div>
              ) : null}
            </>
          )}
        </div>
      </Card>

      <div class="mt-auto flex items-center justify-end gap-1.5 pt-1">
        <Button id="btn-reset-mode" variant="outline" hidden={!showReset} onClick={onResetMode}>
          {t("resetModeBtn", "Reset Built-in")}
        </Button>
        <Button id="btn-delete-mode" variant="destructive" hidden={!showDelete} onClick={onDeleteMode}>
          {t("deleteModeBtn", "Delete")}
        </Button>
        <Button id="btn-save-mode" variant="default" onClick={onSaveMode}>
          {t("saveModeBtn", "Save Template")}
        </Button>
      </div>

      <VarPickerPopover
        open={picker.open}
        items={filteredVars}
        activeIndex={clampedPickerIdx}
        hasActiveCard={hasActiveCard}
        anchorRect={picker.anchorRect}
        t={t}
        onHoverIndex={(idx) => setPicker((prev) => ({ ...prev, activeIndex: idx }))}
        onSelect={insertVariable}
        onClose={() => setPicker((prev) => ({ ...prev, open: false }))}
      />
    </div>
  );
}
