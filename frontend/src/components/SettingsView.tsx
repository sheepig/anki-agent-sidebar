import { ArrowLeft, FileText, Folder, Layers } from "lucide-preact";
import {
  SettingsModesPanel,
  type ModeEditorForm,
  type ModeFormUpdater,
} from "@/components/SettingsModesPanel";
import { SettingsProjectPanel, type ProjectSettingsForm } from "@/components/SettingsProjectPanel";
import { SettingsPromptsPanel, type PromptsSettingsForm } from "@/components/SettingsPromptsPanel";
import { Button } from "@/components/ui/button";
import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import type {
  CardVariable,
  LanguageOption,
  SettingsTab,
  StudyMode,
  TranslateFn,
} from "@/lib/types";
import { cn } from "@/lib/utils";

export interface SettingsNotice {
  message: string;
  isError: boolean;
}

export interface SettingsViewProps {
  open: boolean;
  activeTab: SettingsTab;
  notice: SettingsNotice | null;
  language: string;
  languages: LanguageOption[];
  modes: StudyMode[];
  projectForm: ProjectSettingsForm;
  promptsForm: PromptsSettingsForm;
  modeForm: ModeEditorForm;
  cardVariables: CardVariable[];
  hasActiveCard: boolean;
  noteTypeFields: Record<string, string[]>;
  activeNoteType: string;
  t: TranslateFn;
  onClose: () => void;
  onSelectTab: (tab: SettingsTab) => void;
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
  onPromptsChange: (patch: Partial<PromptsSettingsForm>) => void;
  onSavePrompts: () => void;
  onSelectModeToEdit: (modeId: string) => void;
  onStartNewMode: () => void;
  onUpdateModeForm: (updater: ModeFormUpdater) => void;
  onSaveMode: () => void;
  onResetMode: () => void;
  onDeleteMode: () => void;
}

export function SettingsView(props: SettingsViewProps) {
  const { open, activeTab, notice, t, onClose, onSelectTab } = props;
  const backLabel = t("backToChatBtn", "Chat");

  return (
    <section
      id="settings-view"
      hidden={!open}
      class="flex min-h-0 flex-1 flex-col overflow-hidden bg-background"
    >
      <div class="flex shrink-0 items-center gap-1.5 border-b border-border bg-card px-2.5 py-2">
        <Button
          id="btn-settings-back"
          variant="secondary"
          size="icon"
          title={backLabel}
          aria-label={backLabel}
          onClick={onClose}
        >
          <ArrowLeft class="h-3.5 w-3.5" aria-hidden="true" />
        </Button>

        <TabsList>
          <TabsTrigger
            id="tab-project"
            data-tab="project"
            active={activeTab === "project"}
            onClick={() => onSelectTab("project")}
          >
            <Folder class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span class="truncate">{t("tabProject", "Project")}</span>
          </TabsTrigger>
          <TabsTrigger
            id="tab-prompts"
            data-tab="prompts"
            active={activeTab === "prompts"}
            onClick={() => onSelectTab("prompts")}
          >
            <FileText class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span class="truncate">{t("tabPrompts", "Prompts")}</span>
          </TabsTrigger>
          <TabsTrigger
            id="tab-modes"
            data-tab="modes"
            active={activeTab === "modes"}
            onClick={() => onSelectTab("modes")}
          >
            <Layers class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span class="truncate">{t("tabModes", "Templates")}</span>
          </TabsTrigger>
        </TabsList>
      </div>

      <div
        id="settings-notice"
        hidden={!notice}
        class={cn(
          "mx-2.5 mt-2 shrink-0 rounded-md border px-2.5 py-1.5 text-xs font-medium",
          notice?.isError
            ? "is-error border-destructive-border bg-destructive-soft text-destructive"
            : "border-success-border bg-success-soft text-success",
        )}
      >
        {notice?.message || ""}
      </div>

      <SettingsProjectPanel
        active={activeTab === "project"}
        language={props.language}
        languages={props.languages}
        form={props.projectForm}
        noteTypeFields={props.noteTypeFields}
        activeNoteType={props.activeNoteType}
        cardVariables={props.cardVariables}
        t={t}
        onLanguageChange={props.onLanguageChange}
        onAutoAllowToolsChange={props.onAutoAllowToolsChange}
        onConfirmNoteWriteChange={props.onConfirmNoteWriteChange}
        onAutoRolloverChange={props.onAutoRolloverChange}
        onSetCardContextInjection={props.onSetCardContextInjection}
        onSetMcpTools={props.onSetMcpTools}
        onDeckInputChange={props.onDeckInputChange}
        onDeckSelectCommit={props.onDeckSelectCommit}
        onProjectDirChange={props.onProjectDirChange}
        onBrowseProjectDir={props.onBrowseProjectDir}
        onManageAuth={props.onManageAuth}
        onResetProject={props.onResetProject}
        onSaveProject={props.onSaveProject}
      />

      <SettingsPromptsPanel
        active={activeTab === "prompts"}
        form={props.promptsForm}
        t={t}
        onChange={props.onPromptsChange}
        onSave={props.onSavePrompts}
      />

      <SettingsModesPanel
        active={activeTab === "modes"}
        modes={props.modes}
        form={props.modeForm}
        cardVariables={props.cardVariables}
        hasActiveCard={props.hasActiveCard}
        noteTypeFields={props.noteTypeFields}
        activeNoteType={props.activeNoteType}
        t={t}
        onSelectModeToEdit={props.onSelectModeToEdit}
        onStartNewMode={props.onStartNewMode}
        onUpdateForm={props.onUpdateModeForm}
        onSaveMode={props.onSaveMode}
        onResetMode={props.onResetMode}
        onDeleteMode={props.onDeleteMode}
      />
    </section>
  );
}
