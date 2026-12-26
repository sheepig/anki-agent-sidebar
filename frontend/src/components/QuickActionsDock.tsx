import { ArrowUpRight, Zap } from "lucide-preact";
import { normalizeQuickActions, resolveTemplate } from "@/lib/template";
import type { CardVariable, QuickAction, StudyMode, TranslateFn } from "@/lib/types";

export interface QuickActionsDockProps {
  mode: StudyMode | null;
  cardVariables: CardVariable[];
  hasActiveCard: boolean;
  t: TranslateFn;
  onTriggerAction: (action: QuickAction, index: number, resolvedText: string) => void;
}

export function QuickActionsDock({
  mode,
  cardVariables,
  hasActiveCard,
  t,
  onTriggerAction,
}: QuickActionsDockProps) {
  const actions = normalizeQuickActions(mode?.quickActions);

  return (
    <section
      id="quick-actions-wrap"
      hidden={actions.length === 0}
      class="flex shrink-0 flex-col gap-1.5 border-t border-border bg-card/70 px-2.5 py-2"
    >
      <div class="flex items-center gap-1 text-[11px] font-semibold text-muted-foreground">
        <Zap class="h-3 w-3 text-primary" aria-hidden="true" />
        <span>{t("quickActionsTitle", "Quick Actions")}</span>
      </div>
      <div id="quick-actions" class="flex flex-wrap gap-1.5">
        {actions.map((action, idx) => {
          const resolved = hasActiveCard
            ? resolveTemplate(action.prompt, cardVariables) || action.prompt
            : action.prompt;
          return (
            <button
              key={`${idx}-${action.label}`}
              type="button"
              title={resolved !== action.label ? resolved : undefined}
              onClick={() => onTriggerAction(action, idx, resolved)}
              class="quick-chip inline-flex max-w-full cursor-pointer items-center gap-1 rounded-full border border-border bg-card px-2.5 py-1 text-[11.5px] font-medium text-foreground transition-colors hover:border-accent-border hover:bg-accent hover:text-accent-foreground"
            >
              <span class="truncate">{action.label}</span>
              <ArrowUpRight class="h-3 w-3 shrink-0 opacity-70" aria-hidden="true" />
            </button>
          );
        })}
      </div>
    </section>
  );
}
