import { FileText, Folder, Globe, KeyRound, Wrench } from "lucide-preact";
import type { JSX } from "preact";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckboxRow } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/select";
import type { CardVariable, LanguageOption, McpToolSetting, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface ProjectSettingsForm {
  decks: string[];
  deckName: string;
  explicitProjectDir: string;
  resolvedProjectDir: string;
  autoAllowAllTools: boolean;
  requireConfirmNoteWrite: boolean;
  rolloverEnabled: boolean;
  cardContextInjectionEnabled: boolean;
  cardContextInjectionFields: string[];
  mcpTools: McpToolSetting[];
}

export interface SettingsProjectPanelProps {
  active: boolean;
  language: string;
  languages: LanguageOption[];
  form: ProjectSettingsForm;
  noteTypeFields: Record<string, string[]>;
  activeNoteType: string;
  cardVariables: CardVariable[];
  t: TranslateFn;
  onLanguageChange: (lang: string) => void;
  onAutoAllowToolsChange: (checked: boolean) => void;
  onConfirmNoteWriteChange: (checked: boolean) => void;
  onAutoRolloverChange: (checked: boolean) => void;
  onSetCardContextInjection: (patch: { enabled?: boolean; fields?: string[] }) => void;
  onSetMcpTools: (updates: Record<string, boolean>) => void;
  onDeckInputChange: (deckName: string) => void;
  onDeckSelectCommit: (deckName: string) => void;
  onProjectDirChange: (dir: string) => void;
  onBrowseProjectDir: () => void;
  onManageAuth: () => void;
  onResetProject: () => void;
  onSaveProject: () => void;
}

const BUILTIN_INJECTION_FIELDS = ["Tags", "Deck", "NoteType", "FrontSide", "BackSide"] as const;
const BUILTIN_INJECTION_LOWER = new Set<string>(BUILTIN_INJECTION_FIELDS.map((f) => f.toLowerCase()));

const MCP_GROUPS: Array<{ key: "read" | "control" | "write"; labelKey: string; fallback: string }> = [
  { key: "read", labelKey: "mcpGroupRead", fallback: "Data & Study History (Read-only)" },
  { key: "control", labelKey: "mcpGroupControl", fallback: "Reviewer & Card Control" },
  { key: "write", labelKey: "mcpGroupWrite", fallback: "Note Edits & Creation" },
];

export function SettingsProjectPanel({
  active,
  language,
  languages,
  form,
  noteTypeFields,
  activeNoteType,
  cardVariables,
  t,
  onLanguageChange,
  onAutoAllowToolsChange,
  onConfirmNoteWriteChange,
  onAutoRolloverChange,
  onSetCardContextInjection,
  onSetMcpTools,
  onDeckInputChange,
  onDeckSelectCommit,
  onProjectDirChange,
  onBrowseProjectDir,
  onManageAuth,
  onResetProject,
  onSaveProject,
}: SettingsProjectPanelProps) {
  const mcpTools = form.mcpTools || [];
  const enabledCount = mcpTools.filter((tool) => tool.enabled).length;

  const selectedFields = form.cardContextInjectionFields || [];
  const selectedLower = new Set(selectedFields.map((f) => f.toLowerCase()));
  const previewByLower = new Map<string, string>();
  for (const item of cardVariables || []) {
    if (item.name && item.preview) {
      previewByLower.set(item.name.toLowerCase(), item.preview);
    }
  }

  const availableNoteFields: string[] = [];
  const seenNoteFields = new Set<string>();
  const addNoteField = (rawName: string) => {
    const cleaned = String(rawName || "").trim();
    const key = cleaned.toLowerCase();
    if (!cleaned || BUILTIN_INJECTION_LOWER.has(key) || seenNoteFields.has(key)) return;
    seenNoteFields.add(key);
    availableNoteFields.push(cleaned);
  };
  for (const f of noteTypeFields[activeNoteType] || []) addNoteField(f);
  for (const [ntName, flds] of Object.entries(noteTypeFields || {})) {
    if (ntName === activeNoteType) continue;
    for (const f of flds || []) addNoteField(f);
  }
  for (const f of selectedFields) addNoteField(f);

  const toggleInjectionField = (fieldName: string, checked: boolean) => {
    const lower = fieldName.toLowerCase();
    const next = checked
      ? selectedLower.has(lower)
        ? selectedFields
        : [...selectedFields, fieldName]
      : selectedFields.filter((item) => item.toLowerCase() !== lower);
    onSetCardContextInjection({ fields: next });
  };

  const handleToggleInjectionEnabled = (checked: boolean) => {
    if (checked && selectedFields.length === 0) {
      const defaults = (noteTypeFields[activeNoteType] || availableNoteFields).filter(Boolean);
      onSetCardContextInjection({ enabled: true, fields: defaults });
      return;
    }
    onSetCardContextInjection({ enabled: checked });
  };

  const setAllMcpTools = (readOnly: boolean) => {
    const updates: Record<string, boolean> = {};
    for (const tool of mcpTools) {
      updates[tool.name] = readOnly ? tool.category === "read" : true;
    }
    onSetMcpTools(updates);
  };
  return (
    <div
      id="panel-project"
      hidden={!active}
      class="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto p-2.5"
    >
      <Card class="flex flex-col gap-2.5 p-2.5">
        <CardHeader>
          <Globe class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>{t("sectionGeneral", "General")}</span>
        </CardHeader>

        <div class="flex flex-col gap-1">
          <label for="setting-language" class="text-[11.5px] font-medium text-muted-foreground">
            {t("languageLabel", "Language")}
          </label>
          <NativeSelect
            id="setting-language"
            value={language}
            onChange={(e: JSX.TargetedEvent<HTMLSelectElement, Event>) =>
              onLanguageChange(e.currentTarget.value)
            }
          >
            {languages.map((item) => (
              <option key={item.code} value={item.code}>
                {item.code === "auto" ? t("languageAuto", item.label) : item.label}
              </option>
            ))}
          </NativeSelect>
        </div>

        <div class="flex flex-col gap-1">
          <CheckboxRow
            id="setting-auto-allow-tools"
            checked={form.autoAllowAllTools}
            label={t("autoAllowToolsLabel", "Always allow agent tool & command execution")}
            onChange={onAutoAllowToolsChange}
          />
          <CheckboxRow
            id="setting-confirm-note-write"
            checked={form.requireConfirmNoteWrite}
            label={t("confirmNoteWriteLabel", "Preview diff before updating Anki cards")}
            onChange={onConfirmNoteWriteChange}
          />
          <CheckboxRow
            id="setting-auto-rollover"
            checked={form.rolloverEnabled}
            label={t("autoRolloverLabel", "Auto-start a new chat when context nears limit")}
            onChange={onAutoRolloverChange}
          />
        </div>
      </Card>

      <Card id="setting-card-injection-card" class="flex flex-col gap-2 p-2.5">
        <div class="flex items-center justify-between gap-1.5">
          <CardHeader>
            <FileText class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
            <span>{t("sectionCardInjection", "Auto-Inject Card Fields")}</span>
            {form.cardContextInjectionEnabled ? (
              <Badge variant="secondary">{String(selectedFields.length)}</Badge>
            ) : null}
          </CardHeader>
          {form.cardContextInjectionEnabled ? (
            <div class="flex items-center gap-1">
              <Button
                id="btn-card-injection-select-all"
                size="xs"
                variant="outline"
                onClick={() =>
                  onSetCardContextInjection({
                    fields: (noteTypeFields[activeNoteType] || availableNoteFields).slice(),
                  })
                }
              >
                {t("cardInjectionSelectAllBtn", "Select Fields")}
              </Button>
              <Button
                id="btn-card-injection-clear"
                size="xs"
                variant="outline"
                onClick={() => onSetCardContextInjection({ fields: [] })}
              >
                {t("cardInjectionClearBtn", "Clear")}
              </Button>
            </div>
          ) : null}
        </div>

        <CheckboxRow
          id="setting-card-injection-enabled"
          checked={form.cardContextInjectionEnabled}
          label={t("cardInjectionEnabledLabel", "Inject selected fields on card switch")}
          onChange={handleToggleInjectionEnabled}
        />

        <p class="text-[11px] leading-snug text-muted-foreground">
          {t(
            "cardInjectionHint",
            "Sent once with your first message on each new card (collapsed in chat) to skip extra MCP reads.",
          )}
        </p>

        {form.cardContextInjectionEnabled ? (
          <div class="flex flex-col gap-2 pt-0.5">
            {availableNoteFields.length > 0 ? (
              <div class="flex flex-col gap-1">
                <div class="text-[10.5px] font-semibold uppercase tracking-wide text-muted-foreground">
                  {t("cardInjectionFieldsLabel", "Card Fields")}
                </div>
                <div class="flex flex-wrap gap-1.5 rounded-md border border-border/70 bg-muted/30 p-1.5">
                  {availableNoteFields.map((fieldName) => {
                    const checked = selectedLower.has(fieldName.toLowerCase());
                    const preview = previewByLower.get(fieldName.toLowerCase());
                    return (
                      <label
                        key={fieldName}
                        title={preview ? `${fieldName}: ${preview}` : fieldName}
                        class={cn(
                          "inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11.5px] transition-colors select-none",
                          checked
                            ? "border-accent-border bg-accent text-foreground"
                            : "border-border/80 bg-card text-muted-foreground hover:bg-muted/70 hover:text-foreground",
                        )}
                      >
                        <input
                          type="checkbox"
                          data-inject-field={fieldName}
                          checked={checked}
                          onChange={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
                            toggleInjectionField(fieldName, e.currentTarget.checked)
                          }
                          class="h-3 w-3 shrink-0 cursor-pointer rounded border-border accent-primary"
                        />
                        <span class="font-mono">{fieldName}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            ) : null}

            <div class="flex flex-col gap-1">
              <div class="text-[10.5px] font-semibold uppercase tracking-wide text-muted-foreground">
                {t("cardInjectionBuiltinsLabel", "Card Info")}
              </div>
              <div class="flex flex-wrap gap-1.5 rounded-md border border-border/70 bg-muted/30 p-1.5">
                {BUILTIN_INJECTION_FIELDS.map((fieldName) => {
                  const checked = selectedLower.has(fieldName.toLowerCase());
                  const preview = previewByLower.get(fieldName.toLowerCase());
                  return (
                    <label
                      key={fieldName}
                      title={preview ? `${fieldName}: ${preview}` : fieldName}
                      class={cn(
                        "inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11.5px] transition-colors select-none",
                        checked
                          ? "border-accent-border bg-accent text-foreground"
                          : "border-border/80 bg-card text-muted-foreground hover:bg-muted/70 hover:text-foreground",
                      )}
                    >
                      <input
                        type="checkbox"
                        data-inject-field={fieldName}
                        checked={checked}
                        onChange={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
                          toggleInjectionField(fieldName, e.currentTarget.checked)
                        }
                        class="h-3 w-3 shrink-0 cursor-pointer rounded border-border accent-primary"
                      />
                      <span class="font-mono">{fieldName}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            {selectedFields.length === 0 ? (
              <p class="text-[11px] text-warning">
                {t("cardInjectionNoFieldsHint", "Select at least one field above to inject.")}
              </p>
            ) : null}
          </div>
        ) : null}
      </Card>

      {mcpTools.length > 0 ? (
        <Card id="setting-mcp-tools-card" class="flex flex-col gap-2 p-2.5">
          <div class="flex items-center justify-between gap-1.5">
            <CardHeader>
              <Wrench class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
              <span>{t("sectionMcpTools", "Anki MCP Tools")}</span>
              <Badge variant="secondary">{`${enabledCount}/${mcpTools.length}`}</Badge>
            </CardHeader>
            <div class="flex items-center gap-1">
              <Button
                id="btn-mcp-enable-all"
                size="xs"
                variant="outline"
                onClick={() => setAllMcpTools(false)}
              >
                {t("mcpEnableAllBtn", "Enable All")}
              </Button>
              <Button
                id="btn-mcp-read-only"
                size="xs"
                variant="outline"
                onClick={() => setAllMcpTools(true)}
              >
                {t("mcpReadOnlyBtn", "Read-only")}
              </Button>
            </div>
          </div>

          <p class="text-[11px] leading-snug text-muted-foreground">
            {t(
              "mcpToolsHint",
              "Enable or disable individual Anki MCP methods exposed to the agent. Changes take effect immediately on tool calls.",
            )}
          </p>

          <div class="flex flex-col gap-2">
            {MCP_GROUPS.map((group) => {
              const items = mcpTools.filter((tool) => tool.category === group.key);
              if (items.length === 0) return null;
              return (
                <div key={group.key} class="flex flex-col gap-1">
                  <div class="text-[10.5px] font-semibold uppercase tracking-wide text-muted-foreground">
                    {t(group.labelKey, group.fallback)}
                  </div>
                  <div class="flex flex-col gap-1 rounded-md border border-border/70 bg-muted/30 p-1.5">
                    {items.map((tool) => (
                      <label
                        key={tool.name}
                        class="flex cursor-pointer items-start gap-2 rounded px-1 py-0.5 text-xs leading-snug text-foreground select-none hover:bg-muted/70"
                      >
                        <input
                          id={`setting-mcp-tool-${tool.name}`}
                          data-mcp-tool={tool.name}
                          type="checkbox"
                          checked={tool.enabled}
                          onChange={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
                            onSetMcpTools({ [tool.name]: e.currentTarget.checked })
                          }
                          class="mt-0.5 h-3.5 w-3.5 shrink-0 cursor-pointer rounded border-border accent-primary"
                        />
                        <span class="min-w-0 flex-1">
                          <span class="block font-mono text-[11.5px] font-medium text-foreground">
                            {tool.name}
                          </span>
                          {tool.description ? (
                            <span class="block text-[11px] leading-snug text-muted-foreground">
                              {tool.description}
                            </span>
                          ) : null}
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      ) : null}

      <Card class="flex flex-col gap-2.5 p-2.5">
        <CardHeader>
          <Folder class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>{t("sectionWorkspace", "Deck Workspace")}</span>
        </CardHeader>

        <div class="flex flex-col gap-1">
          <label for="setting-deck-input" class="text-[11.5px] font-medium text-muted-foreground">
            {t("deckLabel", "Target Deck")}
          </label>
          <Input
            id="setting-deck-input"
            type="text"
            list="deck-list"
            value={form.deckName}
            placeholder={t("deckPlaceholder", "e.g. Japanese::Core 2k")}
            onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
              onDeckInputChange(e.currentTarget.value)
            }
            onChange={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
              onDeckSelectCommit(e.currentTarget.value)
            }
          />
          <datalist id="deck-list">
            {form.decks.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
        </div>

        <div class="flex flex-col gap-1">
          <label for="setting-project-dir" class="text-[11.5px] font-medium text-muted-foreground">
            {t("projectDirLabel", "Bound Project Directory")}
          </label>
          <div class="flex items-center gap-1.5">
            <Input
              id="setting-project-dir"
              type="text"
              value={form.explicitProjectDir}
              placeholder={t("projectDirPlaceholder", "Leave empty to use default deck folder")}
              onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
                onProjectDirChange(e.currentTarget.value)
              }
            />
            <Button id="btn-browse-project" variant="secondary" onClick={onBrowseProjectDir}>
              {t("browseBtn", "Browse...")}
            </Button>
          </div>
          <div
            id="setting-project-resolved"
            class="break-all font-mono text-[11px] text-muted-foreground"
          >
            {`${t("projectSourceLabel", "Active Binding")}: ${form.resolvedProjectDir}`}
          </div>
        </div>
      </Card>

      <Card class="flex flex-col gap-2 p-2.5">
        <CardHeader>
          <KeyRound class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>{t("sectionAgentAuth", "Agent Authentication")}</span>
        </CardHeader>
        <Button id="btn-manage-auth" variant="secondary" class="w-full" onClick={onManageAuth}>
          {t("manageAuthBtn", "Manage Agent Login / API Key")}
        </Button>
      </Card>

      <div class="mt-auto flex items-center justify-end gap-1.5 pt-1">
        <Button id="btn-reset-project" variant="outline" onClick={onResetProject}>
          {t("resetProjectBtn", "Use Default")}
        </Button>
        <Button id="btn-save-project" variant="default" onClick={onSaveProject}>
          {t("saveProjectBtn", "Save Project")}
        </Button>
      </div>
    </div>
  );
}
