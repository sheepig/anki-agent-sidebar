import { Check, ChevronDown, Layers, Pencil, Settings } from "lucide-preact";
import { useState } from "preact/hooks";
import { Button } from "@/components/ui/button";
import { Dropdown, DropdownItem, DropdownMenu } from "@/components/ui/dropdown";
import type { CardContext, StudyMode, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface TopHeaderProps {
  modes: StudyMode[];
  activeModeId: string;
  lastContext: CardContext | null;
  t: TranslateFn;
  onSelectMode: (modeId: string) => void;
  onEditActiveMode: () => void;
  onToggleSettings: () => void;
}

export function TopHeader({
  modes,
  activeModeId,
  lastContext,
  t,
  onSelectMode,
  onEditActiveMode,
  onToggleSettings,
}: TopHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  const activeMode = modes.find((m) => m.id === activeModeId) || null;
  const activeModeLabel = activeMode?.name || activeModeId || "";
  const contextText = lastContext
    ? `${lastContext.deckName || "Deck"} · #${lastContext.cardId ?? ""} (${lastContext.phase || ""})`
    : t("noActiveCard", "No active card");
  const contextTitle = lastContext?.projectDir
    ? `${t("projectSourceLabel", "Project")}: ${lastContext.projectDir}`
    : undefined;

  const editTitle = t("editTemplateTip", "Edit active template");
  const settingsTitle = t("settingsBtn", "Settings");

  return (
    <section
      class="flex flex-col gap-1.5 rounded-lg border border-border bg-card px-2.5 py-2"
      aria-label="Active Template"
    >
      <div class="flex min-w-0 items-center gap-1.5">
        <span
          class="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-accent text-accent-foreground"
          aria-hidden="true"
        >
          <Layers class="h-3.5 w-3.5" />
        </span>

        <div class="flex min-w-0 flex-1 items-center">
          <Dropdown
            id="mode-picker"
            open={menuOpen}
            onClose={() => setMenuOpen(false)}
            class="max-w-full"
          >
            <button
              id="mode-select"
              type="button"
              aria-label="Study Mode"
              aria-haspopup="listbox"
              aria-expanded={menuOpen ? "true" : "false"}
              data-value={activeModeId}
              onClick={(e: MouseEvent) => {
                e.stopPropagation();
                setMenuOpen((prev) => !prev);
              }}
              class="inline-flex h-6 max-w-full min-w-0 cursor-pointer items-center gap-1 rounded-md px-1.5 text-left transition-colors hover:bg-muted"
            >
              <span
                id="mode-select-label"
                class="min-w-0 truncate text-[13px] font-semibold text-foreground"
              >
                {activeModeLabel}
              </span>
              <ChevronDown
                id="mode-select-caret"
                class={cn(
                  "h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform duration-150",
                  menuOpen && "rotate-180",
                )}
                aria-hidden="true"
              />
            </button>

            <DropdownMenu id="mode-dropdown" open={menuOpen} class="w-[248px]">
              {modes.map((mode) => {
                const isSelected = mode.id === activeModeId;
                return (
                  <DropdownItem
                    key={mode.id}
                    selected={isSelected}
                    data-mode-id={mode.id}
                    class="mode-option"
                    onClick={() => {
                      onSelectMode(mode.id);
                      setMenuOpen(false);
                    }}
                  >
                    <span class="min-w-0 flex-1 truncate">{mode.name}</span>
                    {isSelected ? <Check class="h-3.5 w-3.5 shrink-0 text-primary" /> : null}
                  </DropdownItem>
                );
              })}
            </DropdownMenu>
          </Dropdown>
        </div>

        <div class="flex shrink-0 items-center gap-1">
          <Button
            id="btn-edit-active-mode"
            variant="ghost"
            size="iconSm"
            title={editTitle}
            aria-label={editTitle}
            onClick={onEditActiveMode}
          >
            <Pencil class="h-3.5 w-3.5" />
          </Button>
          <span class="h-3.5 w-px bg-border" aria-hidden="true" />
          <Button
            id="btn-settings"
            variant="ghost"
            size="iconSm"
            title={settingsTitle}
            aria-label={settingsTitle}
            onClick={onToggleSettings}
          >
            <Settings class="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      <div id="context-bar" class="flex min-w-0 items-center">
        <span
          id="context-pill"
          title={contextTitle}
          class="inline-flex max-w-full items-center truncate rounded-md border border-border/80 bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground"
        >
          {contextText}
        </span>
      </div>
    </section>
  );
}
