import { FileText, Globe } from "lucide-preact";
import type { JSX } from "preact";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { TranslateFn } from "@/lib/types";

export interface PromptsSettingsForm {
  globalAgentsMdPath: string;
  resolvedGlobalAgentsMdPath: string;
  globalAgentsMd: string;
  projectAgentsMdPath: string;
  projectAgentsMd: string;
}

export interface SettingsPromptsPanelProps {
  active: boolean;
  form: PromptsSettingsForm;
  t: TranslateFn;
  onChange: (patch: Partial<PromptsSettingsForm>) => void;
  onSave: () => void;
}

export function SettingsPromptsPanel({
  active,
  form,
  t,
  onChange,
  onSave,
}: SettingsPromptsPanelProps) {
  return (
    <div
      id="panel-prompts"
      hidden={!active}
      class="flex min-h-0 flex-1 flex-col gap-2.5 overflow-y-auto p-2.5"
    >
      <Card class="flex flex-col gap-2 p-2.5">
        <CardHeader>
          <Globe class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>{t("globalAgentsLabel", "Global Default Prompt (AGENTS.md)")}</span>
        </CardHeader>

        <div class="flex flex-col gap-1">
          <label
            for="setting-global-agents-path"
            class="text-[11.5px] font-medium text-muted-foreground"
          >
            {t("globalAgentsPathLabel", "Global AGENTS.md Path")}
          </label>
          <Input
            id="setting-global-agents-path"
            type="text"
            value={form.globalAgentsMdPath}
            placeholder={t("globalAgentsPathPlaceholder", "Leave empty for user_files/AGENTS.md")}
            onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
              onChange({ globalAgentsMdPath: e.currentTarget.value })
            }
          />
          <div
            id="setting-global-agents-resolved"
            class="break-all font-mono text-[11px] text-muted-foreground"
          >
            {form.resolvedGlobalAgentsMdPath}
          </div>
        </div>

        <Textarea
          id="setting-global-agents-md"
          rows={10}
          value={form.globalAgentsMd}
          placeholder={t("globalAgentsPlaceholder", "Global instructions shared across all decks...")}
          class="min-h-[190px] resize-y font-mono text-xs"
          onInput={(e: JSX.TargetedEvent<HTMLTextAreaElement, Event>) =>
            onChange({ globalAgentsMd: e.currentTarget.value })
          }
        />
      </Card>

      <Card class="flex flex-col gap-2 p-2.5">
        <CardHeader>
          <FileText class="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>{t("projectAgentsLabel", "Current Project Prompt (AGENTS.md)")}</span>
        </CardHeader>
        <div
          id="setting-project-agents-path"
          class="break-all font-mono text-[11px] text-muted-foreground"
        >
          {form.projectAgentsMdPath}
        </div>
        <Textarea
          id="setting-project-agents-md"
          rows={10}
          value={form.projectAgentsMd}
          placeholder={t("projectAgentsPlaceholder", "Project-specific instructions for this deck...")}
          class="min-h-[190px] resize-y font-mono text-xs"
          onInput={(e: JSX.TargetedEvent<HTMLTextAreaElement, Event>) =>
            onChange({ projectAgentsMd: e.currentTarget.value })
          }
        />
      </Card>

      <div class="mt-auto flex items-center justify-end gap-1.5 pt-1">
        <Button id="btn-save-prompts" variant="default" onClick={onSave}>
          {t("savePromptsBtn", "Save Prompts")}
        </Button>
      </div>
    </div>
  );
}
