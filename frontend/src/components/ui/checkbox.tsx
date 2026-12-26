import type { JSX } from "preact";
import { cn } from "@/lib/utils";

export interface CheckboxRowProps {
  id: string;
  checked: boolean;
  label: string;
  onChange: (checked: boolean) => void;
  class?: string;
}

export function CheckboxRow({ id, checked, label, onChange, class: className }: CheckboxRowProps) {
  return (
    <label
      class={cn(
        "flex cursor-pointer items-start gap-2 rounded-md py-0.5 text-xs leading-snug text-foreground select-none",
        className,
      )}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(e: JSX.TargetedEvent<HTMLInputElement, Event>) => onChange(e.currentTarget.checked)}
        class="mt-0.5 h-3.5 w-3.5 shrink-0 cursor-pointer accent-primary rounded border-border"
      />
      <span>{label}</span>
    </label>
  );
}
