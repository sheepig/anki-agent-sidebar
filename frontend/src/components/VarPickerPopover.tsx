import { useEffect, useRef } from "preact/hooks";
import { Badge } from "@/components/ui/badge";
import type { CardVariable, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface VarPickerPopoverProps {
  open: boolean;
  items: CardVariable[];
  activeIndex: number;
  hasActiveCard: boolean;
  anchorRect: { left: number; top: number; bottom: number; width: number } | null;
  t: TranslateFn;
  onHoverIndex: (index: number) => void;
  onSelect: (entry: CardVariable) => void;
  onClose: () => void;
}

export function VarPickerPopover({
  open,
  items,
  activeIndex,
  hasActiveCard,
  anchorRect,
  t,
  onHoverIndex,
  onSelect,
  onClose,
}: VarPickerPopoverProps) {
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocMouseDown = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (menuRef.current && target && menuRef.current.contains(target)) return;
      if (target && target.closest && target.closest("[data-var-picker-trigger]")) return;
      if (target && target.classList.contains("qa-prompt-input")) return;
      onClose();
    };
    document.addEventListener("mousedown", onDocMouseDown);
    return () => document.removeEventListener("mousedown", onDocMouseDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open || !menuRef.current) return;
    const activeNode = menuRef.current.querySelector(".var-picker-item.is-active");
    if (activeNode) {
      activeNode.scrollIntoView({ block: "nearest" });
    }
  }, [open, activeIndex]);

  const vw = typeof window !== "undefined" ? window.innerWidth || 360 : 360;
  const vh = typeof window !== "undefined" ? window.innerHeight || 640 : 640;
  let style: Record<string, string> = {};
  if (open && anchorRect) {
    const width = Math.min(Math.max(anchorRect.width, 230), vw - 16);
    const left = Math.max(8, Math.min(anchorRect.left, vw - width - 8));
    const estHeight = 250;
    const spaceBelow = vh - anchorRect.bottom - 8;
    const spaceAbove = anchorRect.top - 8;
    const top =
      spaceBelow >= estHeight || spaceBelow >= spaceAbove
        ? Math.min(anchorRect.bottom + 4, vh - estHeight - 8)
        : Math.max(8, anchorRect.top - estHeight - 4);
    style = {
      width: `${width}px`,
      left: `${left}px`,
      top: `${top}px`,
    };
  }

  return (
    <div
      id="card-var-picker"
      ref={menuRef}
      role="listbox"
      hidden={!open}
      style={style}
      class="var-picker-popover fixed z-50 flex max-h-[260px] flex-col overflow-hidden rounded-lg border border-border bg-popover text-popover-foreground shadow-[var(--shadow-menu)]"
    >
      <div class="flex items-center justify-between gap-2 border-b border-border bg-muted/60 px-2.5 py-1.5">
        <span class="text-[11px] font-semibold text-foreground">
          {t("varPickerTitle", "Card Variables")}
        </span>
        <Badge variant={hasActiveCard ? "success" : "secondary"}>
          {hasActiveCard
            ? t("varPickerActiveCard", "Active card values")
            : t("varPickerNoCard", "No open card")}
        </Badge>
      </div>

      <div class="flex-1 overflow-y-auto p-1">
        {items.length === 0 ? (
          <div class="px-2 py-3 text-center text-xs text-muted-foreground">
            {t("varPickerNoMatch", "No matching card variables")}
          </div>
        ) : (
          items.map((entry, idx) => {
            const isActive = idx === activeIndex;
            const hasLive = hasActiveCard && entry.hasValue;
            const previewText = hasActiveCard
              ? entry.hasValue
                ? entry.preview || entry.value
                : t("varPickerEmptyValue", "(empty on current card)")
              : t("varPickerOpenCardHint", "Open a card to preview live value");
            return (
              <div
                key={entry.name}
                role="option"
                data-var-name={entry.name}
                aria-selected={isActive ? "true" : "false"}
                onMouseEnter={() => onHoverIndex(idx)}
                onMouseDown={(e: MouseEvent) => {
                  e.preventDefault();
                  onSelect(entry);
                }}
                class={cn(
                  "var-picker-item flex cursor-pointer flex-col gap-0.5 rounded-md px-2 py-1.5 transition-colors",
                  isActive ? "is-active bg-accent text-accent-foreground" : "hover:bg-muted",
                )}
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="font-mono text-[11.5px] font-semibold text-foreground">
                    {entry.token}
                  </span>
                  <Badge variant={entry.kind === "builtin" ? "secondary" : "default"}>
                    {entry.kind === "builtin"
                      ? t("varKindBuiltin", "Card Info")
                      : t("varKindField", "Field")}
                  </Badge>
                </div>
                <div
                  title={hasLive ? entry.value || entry.preview : undefined}
                  class={cn(
                    "truncate text-[11px]",
                    hasLive ? "text-muted-foreground" : "italic text-muted-foreground/75",
                  )}
                >
                  {previewText}
                </div>
              </div>
            );
          })
        )}
      </div>

      <div class="border-t border-border bg-muted/50 px-2.5 py-1 text-[10.5px] text-muted-foreground">
        {t("varPickerKeysHint", "↑↓ Navigate · Enter Insert · Esc Close")}
      </div>
    </div>
  );
}
