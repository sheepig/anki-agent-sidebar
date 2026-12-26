import type { JSX } from "preact";
import { cn } from "@/lib/utils";

export function TabsList({ class: className, ...props }: JSX.HTMLAttributes<HTMLElement>) {
  return (
    <nav
      role="tablist"
      class={cn("grid flex-1 min-w-0 grid-cols-3 gap-1", className as string)}
      {...props}
    />
  );
}

export type TabsTriggerProps = JSX.HTMLAttributes<HTMLButtonElement> & {
  active: boolean;
};

export function TabsTrigger({ class: className, active, ...props }: TabsTriggerProps) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active ? "true" : "false"}
      class={cn(
        "tab-btn inline-flex min-w-0 items-center justify-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-1.5 text-xs font-medium leading-tight transition-colors cursor-pointer",
        active
          ? "active border-accent-border bg-accent text-accent-foreground font-semibold"
          : "border-transparent bg-transparent text-muted-foreground hover:bg-muted hover:text-foreground",
        className as string,
      )}
      {...props}
    />
  );
}
